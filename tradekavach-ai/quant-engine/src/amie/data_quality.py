"""Data quality diagnostics: outlier spikes, flatlines, staleness & composite quality score."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

import numpy as np
import pandas as pd

from amie.data import validate_bars


def assess_data_quality(
    bars: pd.DataFrame,
    *,
    max_stale_hours: Optional[float] = None,
    spike_z_threshold: float = 5.0,
    now_utc: Optional[datetime] = None,
) -> Dict[str, Any]:
    """Audit validated OHLCV bars for price spikes, flatlines, zero-volume share, and staleness."""
    df = validate_bars(bars)
    close = df["close"].to_numpy(dtype=float)
    returns = np.diff(close) / close[:-1]
    issues: List[str] = []

    # Outlier spike detection (robust MAD-based z-score)
    med = float(np.median(returns)) if returns.size else 0.0
    mad = float(np.median(np.abs(returns - med))) if returns.size else 0.0
    scale = 1.4826 * mad
    if scale > 0.0:
        z_scores = np.abs((returns - med) / scale)
        spike_count = int(np.sum(z_scores > spike_z_threshold))
    else:
        spike_count = 0
    if spike_count > 0:
        issues.append(f"Detected {spike_count} extreme price spike(s) (|robust z| > {spike_z_threshold}).")

    # Flatline / stale unchanged closes
    flat_runs = int(np.sum(returns == 0.0))
    flat_ratio = float(flat_runs / max(len(returns), 1))
    if flat_ratio > 0.25:
        issues.append(f"High flatline ratio ({flat_ratio:.1%} unchanged closes).")

    # Zero-volume ratio (informational for FX spot)
    zero_vol_ratio = float(np.mean(df["volume"].to_numpy(dtype=float) == 0.0))

    # Optional freshness check
    last_ts = pd.Timestamp(df["timestamp"].iloc[-1]).tz_convert("UTC")
    ref_now = pd.Timestamp(now_utc or datetime.now(timezone.utc))
    if ref_now.tzinfo is None:
        ref_now = ref_now.tz_localize("UTC")
    else:
        ref_now = ref_now.tz_convert("UTC")
    age_hours = max(0.0, float((ref_now - last_ts).total_seconds() / 3600.0))
    is_stale = bool(max_stale_hours is not None and age_hours > max_stale_hours)
    if is_stale:
        issues.append(f"Data is stale ({age_hours:.1f}h old > max {max_stale_hours:.1f}h).")

    score = 100.0
    score -= min(30.0, spike_count * 5.0)
    score -= min(25.0, flat_ratio * 50.0)
    if is_stale:
        score -= 30.0
    score = max(0.0, round(score, 2))

    grade = "EXCELLENT" if score >= 90 else ("GOOD" if score >= 75 else ("DEGRADED" if score >= 50 else "POOR"))
    return {
        "status": grade,
        "quality_score": score,
        "row_count": int(len(df)),
        "last_timestamp": str(last_ts),
        "age_hours": round(age_hours, 2),
        "is_stale": is_stale,
        "spike_count": spike_count,
        "flat_ratio": round(flat_ratio, 4),
        "zero_volume_ratio": round(zero_vol_ratio, 4),
        "issues": issues,
    }
