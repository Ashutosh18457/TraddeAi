"""Moneycontrol-inspired Multi-Factor Market Structure & Breadth Signal Engine.

Combines:
1. Advance/Decline Breadth (ADR)
2. Cross-Sector / Universe Leadership
3. FII/DII Institutional Net Flow (when provided)
4. F&O Open Interest (OI) Buildup & PCR Regime
5. ML Ensemble Probability (RF + XGBoost)

Strictly RESEARCH_ONLY / paper-only intelligence.
"""

from __future__ import annotations

from typing import Any, Dict, Literal, Optional

OIBuildupType = Literal["LONG_BUILDUP", "SHORT_BUILDUP", "SHORT_COVERING", "LONG_UNWINDING", "NEUTRAL"]


def classify_oi_buildup(price_change_pct: float, oi_change_pct: float) -> OIBuildupType:
    """Classify F&O Open Interest buildup regime from price & OI % changes."""
    if price_change_pct > 0.15 and oi_change_pct > 0.5:
        return "LONG_BUILDUP"
    if price_change_pct < -0.15 and oi_change_pct > 0.5:
        return "SHORT_BUILDUP"
    if price_change_pct > 0.15 and oi_change_pct < -0.5:
        return "SHORT_COVERING"
    if price_change_pct < -0.15 and oi_change_pct < -0.5:
        return "LONG_UNWINDING"
    return "NEUTRAL"


def compute_market_structure_signals(
    *,
    ml_prob_up: float,
    advances: int,
    declines: int,
    sector_returns_pct: Optional[Dict[str, float]] = None,
    fii_net_cr: Optional[float] = None,
    dii_net_cr: Optional[float] = None,
    pcr: Optional[float] = None,
    oi_buildup: OIBuildupType = "NEUTRAL",
    global_cue_pct: Optional[float] = None,
) -> Dict[str, Any]:
    """Compute multi-factor market structure & breadth scores alongside ML ensemble probability."""
    total_issues = max(advances + declines, 1)
    advance_ratio = advances / total_issues
    adr = advances / max(declines, 1)
    # Map advance_ratio [0, 1] -> breadth_score [-1, +1]
    breadth_score = max(-1.0, min(1.0, (advance_ratio - 0.5) * 2.0))

    if advance_ratio >= 0.60:
        breadth_regime = "BULLISH_BREADTH"
    elif advance_ratio <= 0.40:
        breadth_regime = "BEARISH_BREADTH"
    else:
        breadth_regime = "MIXED_BREADTH"

    # Sector / universe leadership
    sectors = sector_returns_pct or {}
    pos_sectors = sum(1 for v in sectors.values() if v > 0.0)
    neg_sectors = sum(1 for v in sectors.values() if v < 0.0)
    avg_sector_ret = sum(sectors.values()) / len(sectors) if sectors else 0.0

    # Institutional flow score (FII + DII net cash in Rs Cr)
    flow_score = 0.0
    flow_regime = "NEUTRAL"
    if fii_net_cr is not None or dii_net_cr is not None:
        net_inst = float(fii_net_cr or 0.0) + float(dii_net_cr or 0.0)
        flow_score = max(-1.0, min(1.0, net_inst / 5000.0))
        if net_inst >= 1000.0:
            flow_regime = "INSTITUTIONAL_ACCUMULATION"
        elif net_inst <= -1000.0:
            flow_regime = "INSTITUTIONAL_DISTRIBUTION"

    # Derivatives / OI + PCR score
    oi_map: Dict[OIBuildupType, float] = {
        "LONG_BUILDUP": 0.6,
        "SHORT_COVERING": 0.3,
        "NEUTRAL": 0.0,
        "LONG_UNWINDING": -0.3,
        "SHORT_BUILDUP": -0.6,
    }
    oi_score = oi_map.get(oi_buildup, 0.0)
    if pcr is not None:
        # Contrarian/supportive PCR: >1.2 bullish support, <0.75 bearish pressure
        if pcr >= 1.2:
            oi_score = min(1.0, oi_score + 0.25)
        elif pcr <= 0.75:
            oi_score = max(-1.0, oi_score - 0.25)

    # Global cue score
    global_score = max(-1.0, min(1.0, float(global_cue_pct or 0.0) / 2.0))

    # Blend ML probability (60%) with market structure factors (40%)
    ml_centered = (ml_prob_up - 0.5) * 2.0
    structure_score = 0.45 * breadth_score + 0.25 * flow_score + 0.20 * oi_score + 0.10 * global_score
    composite_centered = 0.60 * ml_centered + 0.40 * structure_score
    blended_prob_up = max(0.01, min(0.99, 0.5 + composite_centered / 2.0))
    conviction_score = round(abs(composite_centered) * 100.0, 1)

    return {
        "advances": int(advances),
        "declines": int(declines),
        "advance_decline_ratio": round(adr, 3),
        "advance_pct": round(advance_ratio * 100.0, 1),
        "breadth_regime": breadth_regime,
        "positive_sectors": int(pos_sectors),
        "negative_sectors": int(neg_sectors),
        "avg_universe_return_pct": round(avg_sector_ret, 3),
        "flow_regime": flow_regime,
        "oi_buildup": oi_buildup,
        "pcr": round(pcr, 3) if pcr is not None else None,
        "blended_probability_up": round(blended_prob_up, 4),
        "conviction_score": conviction_score,
    }
