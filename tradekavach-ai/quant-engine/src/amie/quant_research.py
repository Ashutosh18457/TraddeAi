"""Quantitative Research Engine: time-series stats, mean reversion, momentum, anomalies & bootstrap CI."""

from __future__ import annotations

from typing import Any, Dict

import numpy as np
import pandas as pd

from amie.data import validate_bars


def analyze_market_statistics(bars: pd.DataFrame) -> Dict[str, Any]:
    """Compute causal descriptive, trend, volatility, momentum, mean-reversion & anomaly stats."""
    df = validate_bars(bars)
    close = df["close"].astype(float)
    returns = close.pct_change().dropna().to_numpy(dtype=float)

    mean_ret = float(np.mean(returns))
    vol_daily = float(np.std(returns, ddof=1)) if returns.size > 1 else 0.0
    vol_annual = float(vol_daily * np.sqrt(252.0))

    # Lag-1 autocorrelation (>0 momentum persistence, <0 mean reversion)
    autocorr_1 = float(pd.Series(returns).autocorr(lag=1)) if returns.size > 5 else 0.0

    # Price z-score vs 20-bar rolling mean (mean reversion signal)
    roll_mean = close.rolling(20).mean().iloc[-1]
    roll_std = close.rolling(20).std().iloc[-1]
    zscore_20 = float((close.iloc[-1] - roll_mean) / roll_std) if roll_std and np.isfinite(roll_std) else 0.0

    # Trend slope proxy (EMA20 vs EMA50)
    ema20 = float(close.ewm(span=20, adjust=False).mean().iloc[-1])
    ema50 = float(close.ewm(span=50, adjust=False).mean().iloc[-1])
    trend_strength = (ema20 / ema50 - 1.0) if ema50 > 0 else 0.0
    trend_label = "UPTREND" if trend_strength > 0.005 else ("DOWNTREND" if trend_strength < -0.005 else "SIDEWAYS")

    # Last-bar return anomaly check
    last_ret = float(returns[-1]) if returns.size else 0.0
    last_z = float((last_ret - mean_ret) / vol_daily) if vol_daily > 0 else 0.0
    is_anomaly = abs(last_z) >= 3.0

    # Skewness & excess kurtosis (tail risk awareness)
    s = pd.Series(returns)
    skew = float(s.skew()) if returns.size > 3 else 0.0
    kurt = float(s.kurt()) if returns.size > 4 else 0.0

    return {
        "bars_analyzed": int(len(df)),
        "mean_return": round(mean_ret, 6),
        "daily_volatility": round(vol_daily, 6),
        "annualized_volatility": round(vol_annual, 6),
        "lag1_autocorrelation": round(autocorr_1, 4) if np.isfinite(autocorr_1) else 0.0,
        "market_behaviour": "MEAN_REVERTING" if autocorr_1 < -0.05 else ("MOMENTUM" if autocorr_1 > 0.05 else "RANDOM_WALK_LIKE"),
        "price_zscore_20": round(zscore_20, 4),
        "trend": trend_label,
        "trend_strength": round(trend_strength, 6),
        "skewness": round(skew, 4) if np.isfinite(skew) else 0.0,
        "excess_kurtosis": round(kurt, 4) if np.isfinite(kurt) else 0.0,
        "last_return_zscore": round(last_z, 4),
        "unusual_move_detected": bool(is_anomaly),
    }


def correlation_matrix(price_map: Dict[str, pd.Series]) -> Dict[str, Dict[str, float]]:
    """Compute return correlation matrix across multiple aligned asset price series."""
    if len(price_map) < 2:
        raise ValueError("Need at least 2 assets to compute a correlation matrix.")
    rets = pd.DataFrame({k: v.astype(float).pct_change() for k, v in price_map.items()}).dropna()
    if len(rets) < 5:
        raise ValueError("Insufficient overlapping return rows for correlation matrix.")
    corr = rets.corr().round(4)
    return {col: {row: float(corr.loc[row, col]) for row in corr.index} for col in corr.columns}


def bootstrap_sharpe_ci(
    returns: np.ndarray,
    *,
    n_bootstrap: int = 500,
    alpha: float = 0.05,
    seed: int = 42,
) -> Dict[str, float]:
    """Estimate nonparametric bootstrap confidence interval for annualized Sharpe ratio."""
    r = np.asarray(returns, dtype=float)
    r = r[np.isfinite(r)]
    if r.size < 10:
        raise ValueError("Need at least 10 finite returns for bootstrap Sharpe CI.")
    rng = np.random.default_rng(seed)
    samples = []
    for _ in range(n_bootstrap):
        draw = rng.choice(r, size=r.size, replace=True)
        std = float(np.std(draw, ddof=1))
        samples.append((float(np.mean(draw)) / std) * np.sqrt(252.0) if std > 0 else 0.0)
    lo = float(np.quantile(samples, alpha / 2.0))
    hi = float(np.quantile(samples, 1.0 - alpha / 2.0))
    med = float(np.median(samples))
    return {"sharpe_median": round(med, 4), "ci_lower": round(lo, 4), "ci_upper": round(hi, 4), "alpha": alpha}
