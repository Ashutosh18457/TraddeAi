"""Simplicity-First Python SDK for TradeKavach AI (Google Pay simplicity, institutional core).

Users provide market bars and a symbol; the engine automatically handles validation,
quality checks, regime detection, volatility/risk classification, statistical analysis,
and plain-language intelligence outputs with zero technical configuration required.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional

import numpy as np
import pandas as pd

from amie.data import validate_bars
from amie.data_quality import assess_data_quality
from amie.market_data import DataSourceType
from amie.observability import telemetry
from amie.quant_research import analyze_market_statistics
from amie.regime import detect_regimes
from amie.risk_metrics import classify_risk_level, compute_var_cvar


class TradeKavachEngine:
    """Single-entry facade for external platforms, apps, brokers, and SDK consumers."""

    def __init__(self, *, mode: str = "paper") -> None:
        if mode != "paper":
            raise ValueError("Only 'paper' mode is permitted; live execution is strictly disabled.")
        self.mode = "paper"

    def analyze(
        self,
        bars: pd.DataFrame,
        *,
        symbol: str = "ASSET",
        horizon: str = "Next 1-2 Bars",
        source_type: DataSourceType = "SYNTHETIC",
        probability_up: Optional[float] = None,
        is_calibrated: bool = False,
    ) -> Dict[str, Any]:
        """Run full automated market intelligence in one call with plain-language results."""
        with telemetry.track("sdk.analyze"):
            df = validate_bars(bars)
            quality = assess_data_quality(df)
            stats = analyze_market_statistics(df)
            regimes = detect_regimes(df)
            last_regime = str(regimes["composite_regime"].iloc[-1])

            returns = df["close"].astype(float).pct_change().dropna().to_numpy(dtype=float)
            var_info = compute_var_cvar(returns, confidence=0.95, portfolio_value=100_000.0)
            risk_level = classify_risk_level(stats["annualized_volatility"], var_info["var_fraction"])

            last_close = float(df["close"].iloc[-1])
            expected_move_pct = float(stats["daily_volatility"] * 100.0)
            low_range = round(last_close * (1.0 - stats["daily_volatility"]), 4)
            high_range = round(last_close * (1.0 + stats["daily_volatility"]), 4)

            # Plain-language market outlook (never forces a strong call without evidence)
            factors: List[str] = []
            if stats["trend"] == "UPTREND":
                factors.append("Recent price trend is moving upward.")
            elif stats["trend"] == "DOWNTREND":
                factors.append("Recent price trend is moving downward.")
            else:
                factors.append("Market is moving mostly sideways.")

            if stats["unusual_move_detected"]:
                factors.append("Unusual price move detected on the latest bar.")
            if risk_level == "HIGH":
                factors.append("Volatility is elevated — consider smaller position sizes.")
            if source_type != "REAL_MARKET":
                factors.append("Analyzed on synthetic/research data — not real-market validated.")

            if probability_up is not None and is_calibrated:
                if probability_up >= 0.56:
                    outlook = "BULLISH"
                elif probability_up <= 0.44:
                    outlook = "BEARISH"
                else:
                    outlook = "NEUTRAL"
                dir_prob = round(float(probability_up), 4)
                uncertainty = "CALIBRATED_ESTIMATE"
            else:
                outlook = "BULLISH" if stats["trend"] == "UPTREND" else ("BEARISH" if stats["trend"] == "DOWNTREND" else "NEUTRAL")
                dir_prob = None
                uncertainty = "TREND_ONLY_NO_VALIDATED_PROBABILITY"

            return {
                "symbol": symbol.upper(),
                "mode": "paper",
                "market_outlook": outlook,
                "direction_probability": dir_prob,
                "uncertainty_note": uncertainty,
                "market_trend": stats["trend"],
                "market_regime": last_regime,
                "volatility": f"{round(stats['annualized_volatility'] * 100.0, 2)}% annualized",
                "risk_level": risk_level,
                "expected_movement_range": {"low": low_range, "high": high_range, "approx_pct": round(expected_move_pct, 2)},
                "prediction_horizon": horizon,
                "important_factors": factors,
                "data_timestamp": quality["last_timestamp"],
                "data_freshness": "STALE" if quality["is_stale"] else "FRESH",
                "data_quality": quality["status"],
                "data_source_type": source_type,
                "disclaimer": "Educational & research intelligence only. No profit guarantee or live trading order.",
            }
