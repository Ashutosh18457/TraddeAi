"""Phase 11 Probability Calibration — Platt scaling, Isotonic regression, Brier, ECE & reliability diagrams."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, List, Literal, Optional

import numpy as np

CalibrationMethod = Literal["platt", "isotonic"]


def compute_brier_score(y_true: np.ndarray, proba: np.ndarray) -> float:
    y = np.asarray(y_true, dtype=float)
    p = np.clip(np.asarray(proba, dtype=float), 0.0, 1.0)
    return float(np.mean((p - y) ** 2))


def compute_log_loss(y_true: np.ndarray, proba: np.ndarray) -> float:
    from sklearn.metrics import log_loss

    y = np.asarray(y_true, dtype=int)
    p = np.clip(np.asarray(proba, dtype=float), 1e-15, 1.0 - 1e-15)
    return float(log_loss(y, p, labels=[0, 1]))


def build_reliability_diagram(
    y_true: np.ndarray,
    proba: np.ndarray,
    *,
    n_bins: int = 10,
) -> Dict[str, Any]:
    """Compute reliability diagram bins and Expected Calibration Error (ECE)."""
    y = np.asarray(y_true, dtype=float)
    p = np.clip(np.asarray(proba, dtype=float), 0.0, 1.0)
    n = len(y)
    if n == 0:
        return {"ece": 0.0, "n_bins": n_bins, "bins": []}

    edges = np.linspace(0.0, 1.0, n_bins + 1)
    bins: List[Dict[str, Any]] = []
    ece = 0.0

    for i in range(n_bins):
        lo, hi = float(edges[i]), float(edges[i + 1])
        if i == n_bins - 1:
            mask = (p >= lo) & (p <= hi)
        else:
            mask = (p >= lo) & (p < hi)
        count = int(mask.sum())
        if count == 0:
            bins.append(
                {
                    "bin_lower": round(lo, 4),
                    "bin_upper": round(hi, 4),
                    "count": 0,
                    "mean_predicted": None,
                    "empirical_frequency": None,
                    "gap": None,
                }
            )
            continue
        mean_pred = float(p[mask].mean())
        emp_freq = float(y[mask].mean())
        gap = abs(mean_pred - emp_freq)
        ece += (count / n) * gap
        bins.append(
            {
                "bin_lower": round(lo, 4),
                "bin_upper": round(hi, 4),
                "count": count,
                "mean_predicted": round(mean_pred, 6),
                "empirical_frequency": round(emp_freq, 6),
                "gap": round(gap, 6),
            }
        )

    return {"ece": round(float(ece), 6), "n_bins": n_bins, "bins": bins}


@dataclass
class ProbabilityCalibrator:
    """Fits Platt scaling or Isotonic regression strictly on independent validation data."""

    method: CalibrationMethod = "platt"
    _model: Any = None
    is_fitted: bool = False

    def fit(self, raw_proba_val: np.ndarray, y_val: np.ndarray) -> "ProbabilityCalibrator":
        p = np.clip(np.asarray(raw_proba_val, dtype=float), 1e-6, 1.0 - 1e-6)
        y = np.asarray(y_val, dtype=int)
        if len(p) < 10:
            raise ValueError(f"Need at least 10 independent validation samples for calibration; got {len(p)}.")
        if len(np.unique(y)) < 2:
            raise ValueError("Calibration validation set must contain both classes (0 and 1).")

        if self.method == "platt":
            from sklearn.linear_model import LogisticRegression

            logits = np.log(p / (1.0 - p)).reshape(-1, 1)
            lr = LogisticRegression(solver="lbfgs", C=1.0, max_iter=1000)
            lr.fit(logits, y)
            self._model = lr
        elif self.method == "isotonic":
            from sklearn.isotonic import IsotonicRegression

            iso = IsotonicRegression(y_min=0.0, y_max=1.0, out_of_bounds="clip")
            iso.fit(p, y)
            self._model = iso
        else:
            raise ValueError(f"Unsupported calibration method: {self.method!r}")

        self.is_fitted = True
        return self

    def transform(self, raw_proba: np.ndarray) -> np.ndarray:
        if not self.is_fitted or self._model is None:
            raise RuntimeError("ProbabilityCalibrator must be fitted on independent validation data before transform().")
        p = np.clip(np.asarray(raw_proba, dtype=float), 1e-6, 1.0 - 1e-6)
        if self.method == "platt":
            logits = np.log(p / (1.0 - p)).reshape(-1, 1)
            return np.clip(self._model.predict_proba(logits)[:, 1], 0.0, 1.0)
        return np.clip(np.asarray(self._model.transform(p), dtype=float), 0.0, 1.0)


def evaluate_calibration(
    y_true: np.ndarray,
    raw_proba: np.ndarray,
    calibrated_proba: Optional[np.ndarray] = None,
    *,
    method: CalibrationMethod = "platt",
    n_bins: int = 10,
) -> Dict[str, Any]:
    """Compare raw vs calibrated probability quality using Brier score, Log Loss, and ECE."""
    y = np.asarray(y_true, dtype=int)
    raw = np.clip(np.asarray(raw_proba, dtype=float), 0.0, 1.0)
    raw_diag = build_reliability_diagram(y, raw, n_bins=n_bins)

    result: Dict[str, Any] = {
        "method": method,
        "is_calibrated": calibrated_proba is not None,
        "raw": {
            "brier_score": round(compute_brier_score(y, raw), 6),
            "log_loss": round(compute_log_loss(y, raw), 6),
            "ece": raw_diag["ece"],
            "reliability_diagram": raw_diag,
        },
        "warning": (
            "Calibrated on independent validation data."
            if calibrated_proba is not None
            else "UNCALIBRATED raw model probabilities — do NOT display as verified confidence."
        ),
    }

    if calibrated_proba is not None:
        cal = np.clip(np.asarray(calibrated_proba, dtype=float), 0.0, 1.0)
        cal_diag = build_reliability_diagram(y, cal, n_bins=n_bins)
        result["calibrated"] = {
            "brier_score": round(compute_brier_score(y, cal), 6),
            "log_loss": round(compute_log_loss(y, cal), 6),
            "ece": cal_diag["ece"],
            "reliability_diagram": cal_diag,
        }
        result["brier_improvement"] = round(result["raw"]["brier_score"] - result["calibrated"]["brier_score"], 6)
        result["log_loss_improvement"] = round(result["raw"]["log_loss"] - result["calibrated"]["log_loss"], 6)

    return result
