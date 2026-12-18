"""ATR-based dynamic position sizing module integrated with RiskKavach."""

from __future__ import annotations

import math
from datetime import datetime, timezone
from decimal import Decimal
from typing import Any, Dict, List, Optional


def evaluate_atr_position_sizing(
    *,
    atr_fraction: float,
    risk_fraction: float = 0.005,
    max_exposure: float = 1.0,
    account_equity: Optional[Decimal] = None,
    symbol: str = "PORTFOLIO",
    audit_log: Optional[List[Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    """Compute volatility-adjusted exposure using min(max_exposure, risk_fraction / (2 * atr_fraction)).

    Never mutates existing RiskKavach rules; returns structured diagnostics and records an audit entry.
    """
    if not math.isfinite(atr_fraction) or atr_fraction <= 0.0:
        raise ValueError(f"Invalid atr_fraction={atr_fraction!r}. Must be finite and > 0.")
    if not math.isfinite(risk_fraction) or risk_fraction <= 0.0 or risk_fraction > 0.25:
        raise ValueError(f"Invalid risk_fraction={risk_fraction!r}. Must be in (0, 0.25].")
    if not math.isfinite(max_exposure) or max_exposure <= 0.0 or max_exposure > 5.0:
        raise ValueError(f"Invalid max_exposure={max_exposure!r}. Must be in (0, 5.0].")

    raw_exposure = risk_fraction / (2.0 * atr_fraction)
    capped_exposure = min(max_exposure, raw_exposure)
    was_capped = raw_exposure > max_exposure

    suggested_notional = None
    if account_equity is not None:
        if account_equity <= Decimal("0"):
            raise ValueError("account_equity must be > 0.")
        suggested_notional = round(float(account_equity) * capped_exposure, 2)

    audit_entry = {
        "timestamp": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        "symbol": symbol,
        "risk_fraction": round(risk_fraction, 6),
        "max_exposure": round(max_exposure, 6),
        "atr_fraction": round(atr_fraction, 6),
        "raw_exposure": round(raw_exposure, 6),
        "exposure_fraction": round(capped_exposure, 6),
        "was_capped": was_capped,
        "suggested_notional": suggested_notional,
        "note": (
            "Capped at max_exposure due to low volatility."
            if was_capped
            else "Volatility-scaled exposure proxy (educational sizing check, not a stop-loss)."
        ),
    }

    if audit_log is not None:
        audit_log.append(audit_entry)

    return {
        "status": "CAPPED" if was_capped else "SCALED",
        **audit_entry,
    }
