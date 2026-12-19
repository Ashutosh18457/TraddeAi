"""Strategy Research Engine: pluggable StrategyProtocol + Momentum & Mean-Reversion baselines."""

from __future__ import annotations

from typing import Any, Dict, Protocol

import numpy as np
import pandas as pd

from amie.data import validate_bars


class StrategyProtocol(Protocol):
    """Standardized signal strategy interface decoupled from backtest execution."""

    name: str

    def generate_signals(self, bars: pd.DataFrame) -> pd.Series:
        """Return causal signal series in {-1, 0, +1} aligned with bar index."""
        ...


class MomentumStrategy:
    """Causal EMA crossover momentum strategy (baseline benchmark)."""

    def __init__(self, fast_span: int = 12, slow_span: int = 26) -> None:
        if fast_span < 1 or slow_span <= fast_span:
            raise ValueError("Require 1 <= fast_span < slow_span.")
        self.fast_span = fast_span
        self.slow_span = slow_span
        self.name = f"momentum_ema_{fast_span}_{slow_span}"

    def generate_signals(self, bars: pd.DataFrame) -> pd.Series:
        df = validate_bars(bars)
        fast = df["close"].ewm(span=self.fast_span, adjust=False).mean()
        slow = df["close"].ewm(span=self.slow_span, adjust=False).mean()
        sig = pd.Series(np.where(fast > slow, 1, np.where(fast < slow, -1, 0)), index=df.index, dtype=int)
        sig.iloc[: self.slow_span] = 0
        return sig


class MeanReversionStrategy:
    """Causal rolling z-score mean-reversion strategy (baseline benchmark)."""

    def __init__(self, window: int = 20, entry_z: float = 1.5) -> None:
        if window < 5 or entry_z <= 0.0:
            raise ValueError("Require window >= 5 and entry_z > 0.")
        self.window = window
        self.entry_z = entry_z
        self.name = f"mean_reversion_z_{window}_{entry_z}"

    def generate_signals(self, bars: pd.DataFrame) -> pd.Series:
        df = validate_bars(bars)
        mean = df["close"].rolling(self.window).mean()
        std = df["close"].rolling(self.window).std().replace(0.0, np.nan)
        z = (df["close"] - mean) / std
        sig = pd.Series(np.where(z <= -self.entry_z, 1, np.where(z >= self.entry_z, -1, 0)), index=df.index, dtype=int)
        return sig.fillna(0).astype(int)


def evaluate_strategy(
    bars: pd.DataFrame,
    strategy: StrategyProtocol,
    *,
    cost_bps_per_side: float = 2.0,
) -> Dict[str, Any]:
    """Evaluate a causal StrategyProtocol with next-bar execution and round-trip costs."""
    df = validate_bars(bars)
    signals = strategy.generate_signals(df).shift(1).fillna(0).to_numpy(dtype=float)  # next-bar execution!
    next_ret = df["close"].pct_change().fillna(0.0).to_numpy(dtype=float)
    turnover = np.abs(np.diff(np.concatenate([[0.0], signals])))
    cost_rate = cost_bps_per_side / 10_000.0
    net_ret = signals * next_ret - turnover * cost_rate

    equity = np.cumprod(1.0 + net_ret)
    peaks = np.maximum.accumulate(equity)
    max_dd = float(np.max(1.0 - equity / peaks)) if equity.size else 0.0
    mean_r = float(np.mean(net_ret))
    std_r = float(np.std(net_ret, ddof=1)) if net_ret.size > 1 else 0.0
    sharpe = (mean_r / std_r) * np.sqrt(252.0) if std_r > 0 else 0.0

    return {
        "strategy": strategy.name,
        "bars": int(len(df)),
        "active_bars": int(np.sum(signals != 0)),
        "turnover_events": int(np.sum(turnover > 0)),
        "total_return_pct": round(float((equity[-1] - 1.0) * 100.0), 4),
        "sharpe_ratio": round(float(sharpe), 4),
        "max_drawdown_pct": round(max_dd * 100.0, 4),
        "cost_bps_per_side": cost_bps_per_side,
    }
