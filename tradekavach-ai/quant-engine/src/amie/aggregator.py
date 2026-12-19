"""Phase 11 Prediction Aggregator — combines calibrated RF & XGB signals with regime & risk filters."""

from __future__ import annotations

import math
from typing import Any, Dict, List, Literal, Optional

SignalLabel = Literal["BULLISH", "BEARISH", "NEUTRAL", "NO_TRADE"]


def aggregate_predictions(
    *,
    rf_prob_up: float,
    xgb_prob_up: float,
    market_regime: str = "TRENDING",
    trend_direction: Literal["UP", "DOWN", "FLAT"] = "FLAT",
    atr_fraction: float = 0.01,
    is_calibrated: bool = False,
    data_quality_status: str = "VALID",
    risk_halted: bool = False,
    confidence_threshold: float = 0.56,
    max_model_disagreement: float = 0.20,
    max_atr_fraction: float = 0.06,
    rf_weight: float = 0.5,
    xgb_weight: float = 0.5,
) -> Dict[str, Any]:
    """Aggregate independent model probabilities without forcing trades on weak evidence."""
    for name, val in (("rf_prob_up", rf_prob_up), ("xgb_prob_up", xgb_prob_up)):
        if not math.isfinite(val) or not 0.0 <= val <= 1.0:
            raise ValueError(f"Invalid {name}={val!r}; must be finite in [0, 1].")

    reasons: List[str] = []
    weight_sum = rf_weight + xgb_weight
    if weight_sum <= 0.0:
        raise ValueError("Sum of model weights must be > 0.")

    w_rf = rf_weight / weight_sum
    w_xgb = xgb_weight / weight_sum
    agg_prob = w_rf * rf_prob_up + w_xgb * xgb_prob_up
    disagreement = abs(rf_prob_up - xgb_prob_up)

    # Hard NO_TRADE gates
    if risk_halted:
        reasons.append("Risk circuit breaker is active — new signals blocked.")
        return _build_output("NO_TRADE", agg_prob, rf_prob_up, xgb_prob_up, disagreement, market_regime, is_calibrated, data_quality_status, reasons)

    if data_quality_status not in ("VALID", "SYNTHETIC_OK"):
        reasons.append(f"Data quality status '{data_quality_status}' does not meet signal threshold.")
        return _build_output("NO_TRADE", agg_prob, rf_prob_up, xgb_prob_up, disagreement, market_regime, is_calibrated, data_quality_status, reasons)

    if not math.isfinite(atr_fraction) or atr_fraction <= 0.0 or atr_fraction > max_atr_fraction:
        reasons.append(f"Volatility filter triggered (atr_fraction={atr_fraction:.4f} exceeds max {max_atr_fraction:.4f}).")
        return _build_output("NO_TRADE", agg_prob, rf_prob_up, xgb_prob_up, disagreement, market_regime, is_calibrated, data_quality_status, reasons)

    if disagreement > max_model_disagreement:
        reasons.append(f"Models disagree strongly ({disagreement:.3f} > {max_model_disagreement:.3f}).")
        return _build_output("NO_TRADE", agg_prob, rf_prob_up, xgb_prob_up, disagreement, market_regime, is_calibrated, data_quality_status, reasons)

    if not is_calibrated:
        reasons.append("Probabilities are UNCALIBRATED — treat confidence as research-only.")

    # Effective threshold tightens in noisy regimes
    eff_threshold = confidence_threshold
    if market_regime == "SIDEWAYS":
        eff_threshold = min(0.80, confidence_threshold + 0.05)
        reasons.append("Sideways regime: raised confidence threshold by +0.05.")
    elif market_regime == "HIGH_VOLATILITY":
        eff_threshold = min(0.85, confidence_threshold + 0.06)
        reasons.append("High volatility regime: raised confidence threshold by +0.06.")

    # Signal classification with trend confirmation
    signal: SignalLabel
    if agg_prob >= eff_threshold:
        if trend_direction == "DOWN":
            signal = "NEUTRAL"
            reasons.append("Ensemble leans bullish but higher-level trend is DOWN — downgraded to NEUTRAL.")
        else:
            signal = "BULLISH"
            reasons.append(f"Calibrated ensemble {agg_prob:.3f} >= threshold {eff_threshold:.3f} with {trend_direction} trend.")
    elif agg_prob <= (1.0 - eff_threshold):
        if trend_direction == "UP":
            signal = "NEUTRAL"
            reasons.append("Ensemble leans bearish but higher-level trend is UP — downgraded to NEUTRAL.")
        else:
            signal = "BEARISH"
            reasons.append(f"Calibrated ensemble {agg_prob:.3f} <= threshold {1.0 - eff_threshold:.3f} with {trend_direction} trend.")
    else:
        signal = "NEUTRAL"
        reasons.append(f"Insufficient directional edge (ensemble={agg_prob:.3f}, required >= {eff_threshold:.3f} or <= {1.0 - eff_threshold:.3f}).")

    return _build_output(signal, agg_prob, rf_prob_up, xgb_prob_up, disagreement, market_regime, is_calibrated, data_quality_status, reasons)


def _build_output(
    signal: SignalLabel,
    agg_prob: float,
    rf_prob: float,
    xgb_prob: float,
    disagreement: float,
    regime: str,
    is_calibrated: bool,
    data_quality_status: str,
    reasons: List[str],
) -> Dict[str, Any]:
    return {
        "signal": signal,
        "probability_up": round(float(agg_prob), 6),
        "rf_probability_up": round(float(rf_prob), 6),
        "xgb_probability_up": round(float(xgb_prob), 6),
        "model_disagreement": round(float(disagreement), 6),
        "confidence_level": "CALIBRATED" if is_calibrated else "UNCALIBRATED_RESEARCH",
        "market_regime": regime,
        "data_quality_status": data_quality_status,
        "explanations": reasons,
        "advisory_notice": "Research/paper-trading signal only. Not financial advice or a live order.",
    }
