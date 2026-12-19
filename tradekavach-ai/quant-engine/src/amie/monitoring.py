"""Phase 11 Model Monitoring — drift detection, calibration/performance degradation & alerts."""

from __future__ import annotations

from typing import Any, Dict, List, Optional

import numpy as np
import pandas as pd


def compute_psi(reference: np.ndarray, current: np.ndarray, *, n_bins: int = 10) -> float:
    """Compute Population Stability Index (PSI) between reference and current distributions."""
    ref = np.asarray(reference, dtype=float)
    cur = np.asarray(current, dtype=float)
    ref = ref[np.isfinite(ref)]
    cur = cur[np.isfinite(cur)]
    if ref.size < 10 or cur.size < 10:
        return 0.0

    quantiles = np.linspace(0.0, 1.0, n_bins + 1)
    edges = np.unique(np.quantile(ref, quantiles))
    if len(edges) < 3:
        return 0.0

    ref_counts, _ = np.histogram(ref, bins=edges)
    cur_counts, _ = np.histogram(cur, bins=edges)
    ref_pct = np.clip(ref_counts / max(ref.size, 1), 1e-4, 1.0)
    cur_pct = np.clip(cur_counts / max(cur.size, 1), 1e-4, 1.0)
    return float(np.sum((cur_pct - ref_pct) * np.log(cur_pct / ref_pct)))


def monitor_model_health(
    *,
    ref_probabilities: np.ndarray,
    cur_probabilities: np.ndarray,
    ref_features: Optional[pd.DataFrame] = None,
    cur_features: Optional[pd.DataFrame] = None,
    ref_accuracy: Optional[float] = None,
    cur_accuracy: Optional[float] = None,
    ref_brier: Optional[float] = None,
    cur_brier: Optional[float] = None,
    ref_regimes: Optional[pd.Series] = None,
    cur_regimes: Optional[pd.Series] = None,
) -> Dict[str, Any]:
    """Evaluate drift and degradation across predictions, features, calibration & regimes."""
    alerts: List[Dict[str, str]] = []

    pred_psi = compute_psi(ref_probabilities, cur_probabilities)
    if pred_psi >= 0.25:
        alerts.append({"severity": "CRITICAL", "code": "PREDICTION_DRIFT", "message": f"Severe prediction distribution shift (PSI={pred_psi:.3f})."})
    elif pred_psi >= 0.10:
        alerts.append({"severity": "WARNING", "code": "PREDICTION_DRIFT", "message": f"Moderate prediction distribution shift (PSI={pred_psi:.3f})."})

    feature_drift: Dict[str, float] = {}
    if ref_features is not None and cur_features is not None:
        common = [c for c in ref_features.columns if c in cur_features.columns]
        for col in common:
            psi = compute_psi(ref_features[col].to_numpy(dtype=float), cur_features[col].to_numpy(dtype=float))
            feature_drift[col] = round(psi, 4)
            if psi >= 0.25:
                alerts.append({"severity": "CRITICAL", "code": "FEATURE_DRIFT", "message": f"Feature '{col}' drifted significantly (PSI={psi:.3f})."})

    perf_delta: Optional[float] = None
    if ref_accuracy is not None and cur_accuracy is not None:
        perf_delta = round(cur_accuracy - ref_accuracy, 6)
        if perf_delta <= -0.08:
            alerts.append({"severity": "CRITICAL", "code": "ACCURACY_DEGRADATION", "message": f"Accuracy dropped by {abs(perf_delta):.3f} vs reference."})
        elif perf_delta <= -0.04:
            alerts.append({"severity": "WARNING", "code": "ACCURACY_DEGRADATION", "message": f"Accuracy dipped by {abs(perf_delta):.3f} vs reference."})

    brier_delta: Optional[float] = None
    if ref_brier is not None and cur_brier is not None:
        brier_delta = round(cur_brier - ref_brier, 6)
        if brier_delta >= 0.05:
            alerts.append({"severity": "CRITICAL", "code": "CALIBRATION_DEGRADATION", "message": f"Brier score degraded by +{brier_delta:.3f}."})
        elif brier_delta >= 0.02:
            alerts.append({"severity": "WARNING", "code": "CALIBRATION_DEGRADATION", "message": f"Brier score increased by +{brier_delta:.3f}."})

    regime_shift: Dict[str, float] = {}
    if ref_regimes is not None and cur_regimes is not None and len(ref_regimes) > 0 and len(cur_regimes) > 0:
        ref_dist = ref_regimes.value_counts(normalize=True).to_dict()
        cur_dist = cur_regimes.value_counts(normalize=True).to_dict()
        for label in set(ref_dist) | set(cur_dist):
            delta = float(cur_dist.get(label, 0.0) - ref_dist.get(label, 0.0))
            regime_shift[str(label)] = round(delta, 4)
            if abs(delta) >= 0.25:
                alerts.append({"severity": "WARNING", "code": "REGIME_SHIFT", "message": f"Regime '{label}' share shifted by {delta:+.1%}."})

    status = "HEALTHY"
    if any(a["severity"] == "CRITICAL" for a in alerts):
        status = "CRITICAL"
    elif any(a["severity"] == "WARNING" for a in alerts):
        status = "WARNING"

    return {
        "status": status,
        "prediction_psi": round(pred_psi, 4),
        "feature_drift_psi": feature_drift,
        "accuracy_delta": perf_delta,
        "brier_delta": brier_delta,
        "regime_shift": regime_shift,
        "alert_count": len(alerts),
        "alerts": alerts,
    }
