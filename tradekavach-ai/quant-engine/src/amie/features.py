"""Shared causal OHLC feature engineering and leakage-safe label generation."""

from __future__ import annotations

from typing import List

import numpy as np
import pandas as pd

from amie.data import validate_bars

FEATURES: List[str] = [
    "return_1",
    "return_5",
    "ema_gap",
    "volatility",
    "atr_fraction",
    "rsi",
]


def calculate_atr(bars: pd.DataFrame, period: int = 14) -> pd.Series:
    """Calculate Average True Range (ATR) strictly from completed bars."""
    if period < 1:
        raise ValueError("ATR period must be >= 1.")
    df = validate_bars(bars, min_bars=max(period, 2))
    prev_close = df["close"].shift(1)
    true_range = pd.concat(
        [
            df["high"] - df["low"],
            (df["high"] - prev_close).abs(),
            (df["low"] - prev_close).abs(),
        ],
        axis=1,
    ).max(axis=1)
    return true_range.rolling(period).mean()


def compute_features(bars: pd.DataFrame) -> pd.DataFrame:
    """Compute strictly causal features at completed close t (no future info or fitted transforms)."""
    df = validate_bars(bars)
    close = df["close"]
    delta = close.diff()
    up = delta.clip(lower=0.0).rolling(14).mean()
    down = -delta.clip(upper=0.0).rolling(14).mean()
    atr = calculate_atr(df, period=14)
    rs_sum = up + down
    rsi = (100.0 * up / rs_sum).where(rs_sum != 0.0, 50.0)

    out = pd.DataFrame(
        {
            "return_1": close.pct_change(1),
            "return_5": close.pct_change(5),
            "ema_gap": close / close.ewm(span=20, adjust=False).mean() - 1.0,
            "volatility": close.pct_change(1).rolling(20).std(),
            "atr_fraction": atr / close,
            "rsi": rsi,
        },
        index=df.index,
    )
    return out.replace([np.inf, -np.inf], np.nan)


def build_dataset(bars: pd.DataFrame) -> pd.DataFrame:
    """Build supervised dataset with strict temporal alignment.

    Decision occurs at completed close[t].
    Hypothetical execution enters at open[t+1] and exits at open[t+2].
    Label is 1 if (open[t+2] / open[t+1] - 1) > 0, else 0.
    `label_end` equals t + 2 so walk-forward validation can assert `label_end < test.index[0]`.
    """
    df = validate_bars(bars)
    out = compute_features(df)
    out["forward_return"] = df["open"].shift(-2) / df["open"].shift(-1) - 1.0
    out["label_end"] = np.arange(len(df), dtype=int) + 2
    out["target"] = (out["forward_return"] > 0.0).astype(int)
    return out.dropna().copy()
