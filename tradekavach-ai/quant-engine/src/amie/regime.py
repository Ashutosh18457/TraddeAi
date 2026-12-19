"""Phase 11 Market Regime Detection — causal trend & volatility regime classification."""

from __future__ import annotations

from typing import Any, Dict, Literal

import numpy as np
import pandas as pd

from amie.calibration import compute_brier_score, compute_log_loss
from amie.data import validate_bars
from amie.features import calculate_adx, calculate_atr

TrendRegime = Literal["TRENDING", "SIDEWAYS"]
VolRegime = Literal["HIGH_VOLATILITY", "LOW_VOLATILITY"]


def detect_regimes(
    bars: pd.DataFrame,
    *,
    adx_threshold: float = 25.0,
    vol_window: int = 60,
    high_vol_quantile: float = 0.70,
    low_vol_quantile: float = 0.30,
) -> pd.DataFrame:
    """Classify each bar causally into trend and volatility regimes.

    Uses only completed bar history up to t (strictly expanding/rolling backward quantiles).
    """
    df = validate_bars(bars)
    adx_df = calculate_adx(df, period=14)
    atr_frac = calculate_atr(df, period=14) / df["close"]
    rolling_vol = df["close"].pct_change(1).rolling(20).std().fillna(0.0)

    # Causal rolling percentile threshold (minimum 20 bars to stabilize)
    vol_high = rolling_vol.rolling(vol_window, min_periods=20).quantile(high_vol_quantile).fillna(rolling_vol.expanding().quantile(high_vol_quantile))
    vol_low = rolling_vol.rolling(vol_window, min_periods=20).quantile(low_vol_quantile).fillna(rolling_vol.expanding().quantile(low_vol_quantile))

    adx = adx_df["adx"].fillna(0.0)
    trend_regime = pd.Series(
        np.where(adx >= adx_threshold, "TRENDING", "SIDEWAYS"),
        index=df.index,
    )

    vol_regime = pd.Series("NORMAL_VOLATILITY", index=df.index)
    vol_regime = vol_regime.mask(rolling_vol >= vol_high, "HIGH_VOLATILITY")
    vol_regime = vol_regime.mask(rolling_vol <= vol_low, "LOW_VOLATILITY")

    # Composite regime prioritizes extreme volatility, else trend state
    composite = trend_regime.copy()
    composite = composite.mask(vol_regime == "HIGH_VOLATILITY", "HIGH_VOLATILITY")
    composite = composite.mask(vol_regime == "LOW_VOLATILITY", "LOW_VOLATILITY")

    return pd.DataFrame(
        {
            "adx": adx,
            "atr_fraction": atr_frac.fillna(0.0),
            "rolling_vol_20": rolling_vol,
            "trend_regime": trend_regime,
            "vol_regime": vol_regime,
            "composite_regime": composite,
        },
        index=df.index,
    )


def evaluate_regime_performance(
    y_true: np.ndarray,
    proba: np.ndarray,
    regimes: pd.Series,
) -> Dict[str, Dict[str, Any]]:
    """Report model accuracy, log loss, and Brier score separately per market regime."""
    y = np.asarray(y_true, dtype=int)
    p = np.clip(np.asarray(proba, dtype=float), 0.0, 1.0)
    reg_arr = regimes.to_numpy(dtype=str)

    report: Dict[str, Dict[str, Any]] = {}
    for label in ("TRENDING", "SIDEWAYS", "HIGH_VOLATILITY", "LOW_VOLATILITY"):
        mask = reg_arr == label
        count = int(mask.sum())
        if count == 0:
            report[label] = {"count": 0, "accuracy": None, "brier_score": None, "log_loss": None}
            continue
        acc = float(np.mean((p[mask] >= 0.5) == (y[mask] == 1)))
        report[label] = {
            "count": count,
            "accuracy": round(acc, 6),
            "brier_score": round(compute_brier_score(y[mask], p[mask]), 6),
            "log_loss": round(compute_log_loss(y[mask], p[mask]), 6),
        }
    return report
