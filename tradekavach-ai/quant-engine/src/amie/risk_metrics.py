"""Independent institutional Risk Metrics: VaR, Expected Shortfall (CVaR), Stress Testing & Scenarios."""

from __future__ import annotations

from typing import Any, Dict, List, Optional

import numpy as np


def compute_var_cvar(
    returns: np.ndarray,
    *,
    confidence: float = 0.95,
    portfolio_value: float = 100_000.0,
) -> Dict[str, float]:
    """Historical Value at Risk (VaR) and Expected Shortfall (CVaR) — model-independent."""
    if not (0.5 < confidence < 1.0):
        raise ValueError("confidence must be in (0.5, 1.0).")
    if portfolio_value <= 0.0:
        raise ValueError("portfolio_value must be > 0.")

    r = np.asarray(returns, dtype=float)
    r = r[np.isfinite(r)]
    if r.size < 10:
        raise ValueError("Need at least 10 finite return observations for VaR/CVaR.")

    tail_pct = (1.0 - confidence) * 100.0
    var_return = float(np.percentile(r, tail_pct))
    tail = r[r <= var_return]
    cvar_return = float(np.mean(tail)) if tail.size else var_return

    return {
        "confidence": confidence,
        "var_fraction": round(abs(min(0.0, var_return)), 6),
        "cvar_fraction": round(abs(min(0.0, cvar_return)), 6),
        "var_amount": round(abs(min(0.0, var_return)) * portfolio_value, 2),
        "cvar_amount": round(abs(min(0.0, cvar_return)) * portfolio_value, 2),
        "sample_size": int(r.size),
    }


def run_stress_tests(
    *,
    portfolio_value: float,
    weights: Dict[str, float],
    shocks: Optional[Dict[str, float]] = None,
) -> Dict[str, Any]:
    """Evaluate portfolio P&L impact under historical/hypothetical shock scenarios."""
    if portfolio_value <= 0.0:
        raise ValueError("portfolio_value must be > 0.")
    scenario_shocks = shocks or {
        "mild_selloff_-2pct": -0.02,
        "correction_-5pct": -0.05,
        "crash_-10pct": -0.10,
        "extreme_tail_-20pct": -0.20,
    }
    total_gross_exposure = float(sum(abs(w) for w in weights.values()))
    results: List[Dict[str, Any]] = []
    for name, shock in scenario_shocks.items():
        pnl_impact = portfolio_value * total_gross_exposure * shock
        results.append(
            {
                "scenario": name,
                "shock_fraction": shock,
                "estimated_pnl_impact": round(pnl_impact, 2),
                "post_shock_equity": round(max(0.0, portfolio_value + pnl_impact), 2),
            }
        )
    return {
        "portfolio_value": round(portfolio_value, 2),
        "gross_exposure": round(total_gross_exposure, 4),
        "scenarios": results,
    }


def classify_risk_level(annualized_volatility: float, var_fraction_95: float) -> str:
    """Plain-language risk tier for Simplicity-First outputs."""
    if annualized_volatility >= 0.30 or var_fraction_95 >= 0.03:
        return "HIGH"
    if annualized_volatility >= 0.16 or var_fraction_95 >= 0.015:
        return "MEDIUM"
    return "LOW"
