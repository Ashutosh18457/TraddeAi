"""Shared causal OHLCV feature engineering and leakage-safe label generation.

Preserves Phase 9 `FEATURES` / `compute_features` / `build_dataset` contracts
and adds Phase 11 `ADVANCED_FEATURES` / `compute_advanced_features` / `build_advanced_dataset`.
"""

from __future__ import annotations

from typing import List, Optional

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

ADVANCED_FEATURES: List[str] = [
    "return_1",
    "return_5",
    "momentum_10",
    "ema_20_gap",
    "ema_50_gap",
    "ema_200_gap",
    "macd_line",
    "macd_signal",
    "macd_hist",
    "rsi",
    "atr_fraction",
    "adx",
    "bb_pct_b",
    "bb_width",
    "vwap_gap",
    "volume_ratio",
    "rolling_vol_20",
    "htf_trend",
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


def calculate_adx(bars: pd.DataFrame, period: int = 14) -> pd.DataFrame:
    """Calculate causal ADX, +DI, and -DI from completed OHLC bars."""
    df = validate_bars(bars, min_bars=max(period, 2))
    high = df["high"]
    low = df["low"]
    close = df["close"]

    up_move = high.diff()
    down_move = -low.diff()

    plus_dm = pd.Series(np.where((up_move > down_move) & (up_move > 0.0), up_move, 0.0), index=df.index)
    minus_dm = pd.Series(np.where((down_move > up_move) & (down_move > 0.0), down_move, 0.0), index=df.index)

    prev_close = close.shift(1)
    tr = pd.concat(
        [
            high - low,
            (high - prev_close).abs(),
            (low - prev_close).abs(),
        ],
        axis=1,
    ).max(axis=1)

    tr_smooth = tr.ewm(alpha=1.0 / period, adjust=False, min_periods=period).mean()
    plus_di = 100.0 * plus_dm.ewm(alpha=1.0 / period, adjust=False, min_periods=period).mean() / tr_smooth.replace(0.0, np.nan)
    minus_di = 100.0 * minus_dm.ewm(alpha=1.0 / period, adjust=False, min_periods=period).mean() / tr_smooth.replace(0.0, np.nan)

    di_sum = (plus_di + minus_di).replace(0.0, np.nan)
    dx = 100.0 * (plus_di - minus_di).abs() / di_sum
    adx = dx.ewm(alpha=1.0 / period, adjust=False, min_periods=period).mean()

    return pd.DataFrame({"adx": adx, "plus_di": plus_di, "minus_di": minus_di}, index=df.index)


def compute_features(bars: pd.DataFrame) -> pd.DataFrame:
    """Compute strictly causal Phase 9 features at completed close t."""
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


def compute_advanced_features(
    bars: pd.DataFrame,
    *,
    higher_tf_bars: Optional[pd.DataFrame] = None,
) -> pd.DataFrame:
    """Compute strictly causal Phase 11 technical & multi-timeframe features.

    All calculations use only information available at or before completed close[t].
    Higher-timeframe trend is merged with backward `merge_asof` to guarantee zero look-ahead.
    """
    df = validate_bars(bars)
    close = df["close"]
    volume = df["volume"]

    # RSI (14)
    delta = close.diff()
    up = delta.clip(lower=0.0).rolling(14).mean()
    down = -delta.clip(upper=0.0).rolling(14).mean()
    rs_sum = up + down
    rsi = (100.0 * up / rs_sum).where(rs_sum != 0.0, 50.0)

    # EMAs 20 / 50 / 200
    ema_20 = close.ewm(span=20, adjust=False).mean()
    ema_50 = close.ewm(span=50, adjust=False).mean()
    ema_200 = close.ewm(span=200, adjust=False).mean()

    # MACD (12, 26, 9) normalized by close for cross-asset comparability
    ema_12 = close.ewm(span=12, adjust=False).mean()
    ema_26 = close.ewm(span=26, adjust=False).mean()
    macd_line = (ema_12 - ema_26) / close
    macd_signal = macd_line.ewm(span=9, adjust=False).mean()
    macd_hist = macd_line - macd_signal

    # ATR & ADX (14)
    atr = calculate_atr(df, period=14)
    adx_df = calculate_adx(df, period=14)

    # Bollinger Bands (20, 2σ)
    bb_mid = close.rolling(20).mean()
    bb_std = close.rolling(20).std()
    bb_upper = bb_mid + 2.0 * bb_std
    bb_lower = bb_mid - 2.0 * bb_std
    bb_range = (bb_upper - bb_lower).replace(0.0, np.nan)
    bb_pct_b = (close - bb_lower) / bb_range
    bb_width = bb_range / bb_mid.replace(0.0, np.nan)

    # Rolling Causal VWAP (20-bar window when volume > 0; close fallback for FX zero-volume)
    typical_price = (df["high"] + df["low"] + df["close"]) / 3.0
    vol_sum_20 = volume.rolling(20).sum()
    tpv_sum_20 = (typical_price * volume).rolling(20).sum()
    vwap_20 = (tpv_sum_20 / vol_sum_20.replace(0.0, np.nan)).fillna(bb_mid)
    vwap_gap = close / vwap_20 - 1.0

    # Volume ratio (0-safe for FX pairs)
    vol_mean_20 = volume.rolling(20).mean()
    volume_ratio = (volume / vol_mean_20.replace(0.0, np.nan)).fillna(1.0)

    # Multi-timeframe trend feature (strictly backward-looking)
    if higher_tf_bars is not None:
        htf = validate_bars(higher_tf_bars).sort_values("timestamp")
        htf_ema_fast = htf["close"].ewm(span=10, adjust=False).mean()
        htf_ema_slow = htf["close"].ewm(span=30, adjust=False).mean()
        htf_trend_series = pd.DataFrame(
            {
                "timestamp": htf["timestamp"],
                "htf_trend": (htf_ema_fast / htf_ema_slow - 1.0).to_numpy(dtype=float),
            }
        )
        merged = pd.merge_asof(
            df[["timestamp"]].sort_values("timestamp"),
            htf_trend_series,
            on="timestamp",
            direction="backward",
        )
        htf_trend = pd.Series(merged["htf_trend"].to_numpy(dtype=float), index=df.index).fillna(0.0)
    else:
        # Causal proxy derived strictly from lower-frequency EMA50 vs EMA200 slope
        htf_trend = (ema_50 / ema_200 - 1.0).fillna(0.0)

    out = pd.DataFrame(
        {
            "return_1": close.pct_change(1),
            "return_5": close.pct_change(5),
            "momentum_10": close.pct_change(10),
            "ema_20_gap": close / ema_20 - 1.0,
            "ema_50_gap": close / ema_50 - 1.0,
            "ema_200_gap": close / ema_200 - 1.0,
            "macd_line": macd_line,
            "macd_signal": macd_signal,
            "macd_hist": macd_hist,
            "rsi": rsi,
            "atr_fraction": atr / close,
            "adx": adx_df["adx"].fillna(0.0),
            "bb_pct_b": bb_pct_b.fillna(0.5),
            "bb_width": bb_width.fillna(0.0),
            "vwap_gap": vwap_gap.fillna(0.0),
            "volume_ratio": volume_ratio,
            "rolling_vol_20": close.pct_change(1).rolling(20).std(),
            "htf_trend": htf_trend,
        },
        index=df.index,
    )
    return out.replace([np.inf, -np.inf], np.nan)


def build_dataset(bars: pd.DataFrame) -> pd.DataFrame:
    """Build supervised Phase 9 dataset with strict temporal alignment."""
    df = validate_bars(bars)
    out = compute_features(df)
    out["forward_return"] = df["open"].shift(-2) / df["open"].shift(-1) - 1.0
    out["label_end"] = np.arange(len(df), dtype=int) + 2
    out["target"] = (out["forward_return"] > 0.0).astype(int)
    return out.dropna().copy()


def build_advanced_dataset(
    bars: pd.DataFrame,
    *,
    higher_tf_bars: Optional[pd.DataFrame] = None,
) -> pd.DataFrame:
    """Build supervised Phase 11 dataset with strict temporal alignment."""
    df = validate_bars(bars)
    out = compute_advanced_features(df, higher_tf_bars=higher_tf_bars)
    out["forward_return"] = df["open"].shift(-2) / df["open"].shift(-1) - 1.0
    out["label_end"] = np.arange(len(df), dtype=int) + 2
    out["target"] = (out["forward_return"] > 0.0).astype(int)
    return out.dropna().copy()
