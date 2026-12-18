"""Deterministic paper backtesting engine with next-open execution and full risk telemetry."""

from __future__ import annotations

import math
from typing import Any, Dict, List

import numpy as np
import pandas as pd

from amie.config import EngineConfig, ModelName, Symbol
from amie.data import validate_bars
from amie.risk import DrawdownCircuitBreaker, generate_signal
from amie.validation import walk_forward_validate


def _compute_metrics(trades: List[Dict[str, Any]], equity_curve: List[float], initial_equity: float) -> Dict[str, Any]:
    values = pd.Series(equity_curve, dtype=float)
    running_peak = values.cummax()
    dd_series = 1.0 - (values / running_peak)
    max_drawdown = float(dd_series.max()) if not dd_series.empty else 0.0

    trade_count = len(trades)
    if trade_count == 0:
        return {
            "trade_count": 0,
            "win_rate": 0.0,
            "direction_accuracy": 0.0,
            "profit_factor": 0.0,
            "gross_profit": 0.0,
            "gross_loss": 0.0,
            "total_costs": 0.0,
            "sharpe_like_ratio": 0.0,
            "sortino_like_ratio": 0.0,
            "max_drawdown": round(max_drawdown, 6),
            "return_fraction": round(float(equity_curve[-1] / initial_equity - 1.0), 6),
            "drawdown_curve": [round(float(x), 6) for x in dd_series.tolist()],
        }

    net_pnls = np.array([t["net_pnl"] for t in trades], dtype=float)
    wins = net_pnls[net_pnls > 0.0]
    losses = net_pnls[net_pnls < 0.0]
    gross_profit = float(wins.sum()) if wins.size else 0.0
    gross_loss = float(abs(losses.sum())) if losses.size else 0.0
    total_costs = float(sum(t["cost"] for t in trades))
    win_rate = float((net_pnls > 0.0).mean())
    direction_accuracy = float(np.mean([1.0 if t["gross_pnl"] > 0.0 else 0.0 for t in trades]))
    profit_factor = (
        round(gross_profit / gross_loss, 6)
        if gross_loss > 0.0
        else (float("inf") if gross_profit > 0.0 else 0.0)
    )

    # Trade-level return ratios for risk-adjusted telemetry (annualized by sqrt(252) only as illustrative reference)
    trade_returns = np.array([t["net_pnl"] / max(t["equity_before"], 1e-9) for t in trades], dtype=float)
    mean_r = float(trade_returns.mean())
    std_r = float(trade_returns.std(ddof=1)) if trade_returns.size > 1 else 0.0
    downside = trade_returns[trade_returns < 0.0]
    downside_std = float(downside.std(ddof=1)) if downside.size > 1 else 0.0

    sharpe_like = (mean_r / std_r) * math.sqrt(252.0) if std_r > 0.0 else 0.0
    sortino_like = (mean_r / downside_std) * math.sqrt(252.0) if downside_std > 0.0 else 0.0

    return {
        "trade_count": trade_count,
        "win_rate": round(win_rate, 6),
        "direction_accuracy": round(direction_accuracy, 6),
        "profit_factor": profit_factor if math.isfinite(profit_factor) else "INF",
        "gross_profit": round(gross_profit, 4),
        "gross_loss": round(gross_loss, 4),
        "total_costs": round(total_costs, 4),
        "sharpe_like_ratio": round(sharpe_like, 6),
        "sortino_like_ratio": round(sortino_like, 6),
        "max_drawdown": round(max_drawdown, 6),
        "return_fraction": round(float(equity_curve[-1] / initial_equity - 1.0), 6),
        "drawdown_curve": [round(float(x), 6) for x in dd_series.tolist()],
    }


def run_backtest_from_predictions(
    bars: pd.DataFrame,
    predictions: pd.DataFrame,
    symbol: Symbol,
    cfg: EngineConfig,
) -> Dict[str, Any]:
    """Execute deterministic next-open paper backtest over out-of-sample predictions.

    Sequence:
    - Signal calculated at completed close[t].
    - Enter at open[t+1].
    - Exit at open[t+2].
    - Apply round-trip spread + slippage + commission costs.
    - Track compounded equity and peak-to-equity drawdown circuit breaker.
    """
    df = validate_bars(bars)
    equity = cfg.initial_equity
    breaker = DrawdownCircuitBreaker(
        max_drawdown=cfg.max_drawdown,
        peak_equity=equity,
        current_equity=equity,
    )
    per_side_rate = cfg.cost_rate(symbol)
    trades: List[Dict[str, Any]] = []
    sizing_audits: List[Dict[str, Any]] = []
    equity_curve: List[float] = [equity]
    last_exit_idx = -1

    for i, row in predictions.iterrows():
        idx = int(i)
        if breaker.halted:
            break
        if idx + 1 < last_exit_idx:
            continue
        if idx + 2 >= len(df):
            continue

        decision_ts = str(df["timestamp"].iloc[idx])
        decision = generate_signal(
            probability_up=float(row["probability_up"]),
            atr_fraction=float(row["atr_fraction"]),
            cfg=cfg,
            symbol=symbol,
            timestamp=decision_ts,
        )
        if decision["side"] == 0:
            continue

        if decision["sizing_audit"] is not None:
            sizing_audits.append(decision["sizing_audit"])

        entry_price = float(df["open"].iloc[idx + 1])
        exit_price = float(df["open"].iloc[idx + 2])
        entry_time = str(df["timestamp"].iloc[idx + 1])
        exit_time = str(df["timestamp"].iloc[idx + 2])

        equity_before = equity
        notional = equity * decision["exposure_fraction"]
        gross_pnl = notional * decision["side"] * (exit_price / entry_price - 1.0)
        # Round-trip transaction cost charged on entry notional and exit notional alike.
        cost = notional * per_side_rate * (1.0 + exit_price / entry_price)
        net_pnl = gross_pnl - cost
        equity += net_pnl

        equity_curve.append(equity)
        breaker.update(equity, timestamp=exit_time)
        last_exit_idx = idx + 2

        trades.append(
            {
                "decision_index": idx,
                "decision_time": decision_ts,
                "entry_time": entry_time,
                "exit_time": exit_time,
                "side": decision["action"],
                "probability_up": round(float(row["probability_up"]), 6),
                "exposure_fraction": round(float(decision["exposure_fraction"]), 6),
                "entry": entry_price,
                "exit": exit_price,
                "notional": round(notional, 4),
                "gross_pnl": round(gross_pnl, 4),
                "cost": round(cost, 4),
                "net_pnl": round(net_pnl, 4),
                "equity_before": round(equity_before, 4),
                "equity": round(equity, 4),
            }
        )

    metrics = _compute_metrics(trades, equity_curve, cfg.initial_equity)
    return {
        "symbol": symbol,
        "mode": "paper",
        "instrument_costs": cfg.instrument_breakdown(symbol),
        "initial_equity": round(cfg.initial_equity, 4),
        "final_equity": round(equity, 4),
        "halted": breaker.halted,
        "circuit_breaker": breaker.snapshot(),
        "equity_curve": [round(float(x), 4) for x in equity_curve],
        "metrics": metrics,
        "sizing_audit_count": len(sizing_audits),
        "sizing_audits": sizing_audits,
        "trades": trades,
    }


def run_backtest(
    bars: pd.DataFrame,
    symbol: Symbol,
    model_name: ModelName,
    cfg: EngineConfig,
) -> Dict[str, Any]:
    """Full pipeline: strict validation -> purged walk-forward ML -> paper backtest."""
    df = validate_bars(bars)
    predictions, folds = walk_forward_validate(df, model_name, cfg)
    result = run_backtest_from_predictions(df, predictions, symbol, cfg)
    return {
        "symbol": symbol,
        "model": model_name,
        "mode": "paper",
        "seed": cfg.seed,
        "settings": cfg.model_dump(),
        "folds": folds,
        "backtest": result,
        "disclaimer": (
            "Deterministic paper backtest only. No live orders, margin, taxes, or partial-fill simulation. "
            "Synthetic fixture performance does not imply real-world profitability."
        ),
    }
