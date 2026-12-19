"""Phase 11 Upgraded Backtester (v2) — SL/TP, spread/slippage/commission, next-bar fill & no overlap."""

from __future__ import annotations

from typing import Any, Dict, List

import numpy as np
import pandas as pd

from amie.backtest import _compute_metrics
from amie.config import EngineConfig, Symbol
from amie.data import validate_bars
from amie.risk import DrawdownCircuitBreaker, calculate_atr_position_size


def run_backtest_v2(
    bars: pd.DataFrame,
    predictions: pd.DataFrame,
    symbol: Symbol,
    cfg: EngineConfig,
    *,
    proba_col: str = "raw_probability_up",
    stop_loss_atr_mult: float = 1.5,
    take_profit_atr_mult: float = 2.5,
    max_hold_bars: int = 3,
    allow_overlap: bool = False,
) -> Dict[str, Any]:
    """Deterministic next-bar paper backtest with SL/TP, separate cost components, and DD breaker."""
    df = validate_bars(bars)
    cost_info = cfg.instrument_breakdown(symbol)
    spread_rate = float(cost_info["spread_bps"]) / 10_000.0
    slippage_rate = float(cost_info["slippage_bps"]) / 10_000.0
    commission_rate = float(cost_info["commission_bps"]) / 10_000.0
    per_side_rate = spread_rate + slippage_rate + commission_rate

    equity = cfg.initial_equity
    breaker = DrawdownCircuitBreaker(
        max_drawdown=cfg.max_drawdown,
        peak_equity=equity,
        current_equity=equity,
    )

    trades: List[Dict[str, Any]] = []
    equity_curve: List[float] = [equity]
    active_exit_idx = -1

    for i, row in predictions.iterrows():
        idx = int(i)
        if breaker.halted:
            break
        if not allow_overlap and idx + 1 <= active_exit_idx:
            continue
        if idx + 1 >= len(df):
            continue

        prob_up = float(row[proba_col])
        atr_frac = float(row["atr_fraction"])
        if prob_up >= cfg.confidence:
            side = 1
        elif prob_up <= (1.0 - cfg.confidence):
            side = -1
        else:
            continue

        entry_idx = idx + 1
        entry_price = float(df["open"].iloc[entry_idx])
        atr_abs = entry_price * max(atr_frac, 1e-6)
        sl_price = entry_price - side * stop_loss_atr_mult * atr_abs
        tp_price = entry_price + side * take_profit_atr_mult * atr_abs

        exit_idx = min(entry_idx + max(1, max_hold_bars) - 1, len(df) - 1)
        exit_price = float(df["close"].iloc[exit_idx])
        exit_reason = "TIME_EXIT"

        # Conservative intrabar check: SL checked before TP if both touched in the same bar
        for bar_i in range(entry_idx, exit_idx + 1):
            bar_low = float(df["low"].iloc[bar_i])
            bar_high = float(df["high"].iloc[bar_i])
            if side == 1:
                if bar_low <= sl_price:
                    exit_idx = bar_i
                    exit_price = sl_price
                    exit_reason = "STOP_LOSS"
                    break
                if bar_high >= tp_price:
                    exit_idx = bar_i
                    exit_price = tp_price
                    exit_reason = "TAKE_PROFIT"
                    break
            else:
                if bar_high >= sl_price:
                    exit_idx = bar_i
                    exit_price = sl_price
                    exit_reason = "STOP_LOSS"
                    break
                if bar_low <= tp_price:
                    exit_idx = bar_i
                    exit_price = tp_price
                    exit_reason = "TAKE_PROFIT"
                    break

        sizing = calculate_atr_position_size(
            atr_fraction=atr_frac,
            risk_fraction=cfg.risk_fraction,
            max_exposure=cfg.max_exposure,
            symbol=symbol,
            timestamp=str(df["timestamp"].iloc[idx]),
        )

        equity_before = equity
        notional = equity * sizing.capped_exposure
        gross_pnl = notional * side * (exit_price / entry_price - 1.0)
        round_trip_factor = 1.0 + (exit_price / entry_price)
        spread_cost = notional * spread_rate * round_trip_factor
        slippage_cost = notional * slippage_rate * round_trip_factor
        commission_cost = notional * commission_rate * round_trip_factor
        total_cost = spread_cost + slippage_cost + commission_cost
        net_pnl = gross_pnl - total_cost
        equity += net_pnl

        equity_curve.append(equity)
        breaker.update(equity, timestamp=str(df["timestamp"].iloc[exit_idx]))
        active_exit_idx = exit_idx

        trades.append(
            {
                "decision_index": idx,
                "entry_index": entry_idx,
                "exit_index": exit_idx,
                "entry_time": str(df["timestamp"].iloc[entry_idx]),
                "exit_time": str(df["timestamp"].iloc[exit_idx]),
                "side": "BUY" if side == 1 else "SELL",
                "probability_up": round(prob_up, 6),
                "exposure_fraction": round(sizing.capped_exposure, 6),
                "entry": round(entry_price, 6),
                "exit": round(exit_price, 6),
                "stop_loss": round(sl_price, 6),
                "take_profit": round(tp_price, 6),
                "exit_reason": exit_reason,
                "notional": round(notional, 4),
                "gross_pnl": round(gross_pnl, 4),
                "spread_cost": round(spread_cost, 4),
                "slippage_cost": round(slippage_cost, 4),
                "commission_cost": round(commission_cost, 4),
                "cost": round(total_cost, 4),
                "net_pnl": round(net_pnl, 4),
                "equity_before": round(equity_before, 4),
                "equity": round(equity, 4),
            }
        )

    metrics = _compute_metrics(trades, equity_curve, cfg.initial_equity)
    return {
        "symbol": symbol,
        "engine": "backtest_v2",
        "mode": "paper",
        "allow_overlap": allow_overlap,
        "stop_loss_atr_mult": stop_loss_atr_mult,
        "take_profit_atr_mult": take_profit_atr_mult,
        "per_side_cost_bps": round(per_side_rate * 10_000.0, 4),
        "instrument_costs": cost_info,
        "initial_equity": round(cfg.initial_equity, 4),
        "final_equity": round(equity, 4),
        "halted": breaker.halted,
        "circuit_breaker": breaker.snapshot(),
        "equity_curve": [round(float(x), 4) for x in equity_curve],
        "metrics": metrics,
        "trades": trades,
    }
