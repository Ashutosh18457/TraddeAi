"""Autonomous Strategy Discovery, Walk-Forward Backtesting & Overfitting Rejection."""

from __future__ import annotations

from typing import Any, Dict, List, Optional

import numpy as np
import pandas as pd

from amie.config import EngineConfig, Symbol
from amie.data import validate_bars
from amie.strategy import MeanReversionStrategy, MomentumStrategy


def _evaluate_signal_series(
    bars: pd.DataFrame,
    signals: pd.Series,
    *,
    cost_rate: float,
) -> Dict[str, float | int]:
    next_ret = bars["open"].shift(-2) / bars["open"].shift(-1) - 1.0
    pos = signals.astype(float)
    turnover = pos.diff().abs().fillna(pos.abs())
    net_ret = (pos * next_ret - turnover * cost_rate).dropna()
    trades = int((turnover > 0).sum())
    if len(net_ret) < 10:
        return {"trades": trades, "sharpe": 0.0, "total_return": 0.0, "profit_factor": 0.0, "max_drawdown": 1.0}

    arr = net_ret.to_numpy(dtype=float)
    std = float(np.std(arr, ddof=1))
    sharpe = float(np.mean(arr) / std * np.sqrt(252.0)) if std > 1e-12 else 0.0
    equity = np.cumprod(1.0 + arr)
    total_ret = float(equity[-1] - 1.0)
    peaks = np.maximum.accumulate(equity)
    max_dd = float(np.max((peaks - equity) / np.maximum(peaks, 1e-12)))
    gains = float(np.sum(arr[arr > 0]))
    losses = float(abs(np.sum(arr[arr < 0])))
    pf = float(gains / losses) if losses > 1e-12 else (2.0 if gains > 0 else 0.0)

    return {
        "trades": trades,
        "sharpe": round(sharpe, 4),
        "total_return": round(total_ret, 4),
        "profit_factor": round(pf, 4),
        "max_drawdown": round(max_dd, 4),
    }


def discover_and_validate_strategies(
    bars: pd.DataFrame,
    symbol: Symbol,
    config: Optional[EngineConfig] = None,
    *,
    oos_fraction: float = 0.35,
) -> Dict[str, Any]:
    """Generate hypotheses, backtest with costs, detect overfitting, and reject unreliable strategies."""
    cfg = config or EngineConfig()
    df = validate_bars(bars, min_bars=120)
    cost_rate = cfg.cost_rate(symbol)

    split_idx = max(int(len(df) * (1.0 - oos_fraction)), 60)
    is_bars = df.iloc[:split_idx].reset_index(drop=True)
    oos_bars = df.iloc[split_idx:].reset_index(drop=True)

    candidates = [
        MomentumStrategy(8, 21),
        MomentumStrategy(12, 26),
        MomentumStrategy(20, 50),
        MeanReversionStrategy(15, 1.2),
        MeanReversionStrategy(20, 1.5),
        MeanReversionStrategy(30, 2.0),
    ]

    accepted: List[Dict[str, Any]] = []
    rejected: List[Dict[str, Any]] = []

    for strat in candidates:
        is_sig = strat.generate_signals(is_bars)
        oos_sig = strat.generate_signals(oos_bars)
        is_m = _evaluate_signal_series(is_bars, is_sig, cost_rate=cost_rate)
        oos_m = _evaluate_signal_series(oos_bars, oos_sig, cost_rate=cost_rate)

        reasons: List[str] = []
        if int(oos_m["trades"]) < 4:
            reasons.append(f"Insufficient OOS trades ({oos_m['trades']} < 4).")
        if float(oos_m["sharpe"]) <= 0.15:
            reasons.append(f"Weak OOS Sharpe ({oos_m['sharpe']} <= 0.15).")
        if float(oos_m["profit_factor"]) < 1.05:
            reasons.append(f"OOS Profit Factor {oos_m['profit_factor']} < 1.05.")
        if float(oos_m["max_drawdown"]) > cfg.max_drawdown:
            reasons.append(f"OOS Max Drawdown {oos_m['max_drawdown']:.2%} > {cfg.max_drawdown:.2%}.")
        if float(is_m["sharpe"]) > 0.5 and float(oos_m["sharpe"]) < float(is_m["sharpe"]) * 0.4:
            reasons.append("Potential overfitting: OOS Sharpe collapsed >60% vs in-sample.")

        record = {
            "strategy": strat.name,
            "in_sample": is_m,
            "out_of_sample": oos_m,
            "accepted": len(reasons) == 0,
            "rejection_reasons": reasons,
        }
        if len(reasons) == 0:
            accepted.append(record)
        else:
            rejected.append(record)

    accepted.sort(key=lambda r: r["out_of_sample"]["sharpe"], reverse=True)
    return {
        "symbol": symbol,
        "cost_bps_per_side": cfg.cost_bps(symbol),
        "accepted_count": len(accepted),
        "rejected_count": len(rejected),
        "best_strategy": accepted[0] if accepted else None,
        "accepted_strategies": accepted,
        "rejected_strategies": rejected,
    }
