"""ATR volatility-based position sizing and peak-to-equity drawdown circuit breaker."""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from amie.config import EngineConfig


@dataclass(frozen=True)
class PositionSizeAudit:
    """Immutable audit record for an ATR-based dynamic position sizing calculation."""

    timestamp: str
    symbol: str
    risk_fraction: float
    max_exposure: float
    atr_fraction: float
    raw_exposure: float
    capped_exposure: float
    was_capped: bool
    note: str


def calculate_atr_position_size(
    *,
    atr_fraction: float,
    risk_fraction: float,
    max_exposure: float,
    symbol: str = "UNKNOWN",
    timestamp: Optional[str] = None,
) -> PositionSizeAudit:
    """Compute volatility-adjusted exposure: min(max_exposure, risk_fraction / (2 * atr_fraction)).

    Explicitly rejects NaN, infinite, zero, or negative ATR values.
    """
    if not math.isfinite(atr_fraction) or atr_fraction <= 0.0:
        raise ValueError(f"Invalid atr_fraction={atr_fraction!r}. Must be finite and > 0.")
    if not math.isfinite(risk_fraction) or risk_fraction <= 0.0:
        raise ValueError(f"Invalid risk_fraction={risk_fraction!r}. Must be finite and > 0.")
    if not math.isfinite(max_exposure) or max_exposure <= 0.0:
        raise ValueError(f"Invalid max_exposure={max_exposure!r}. Must be finite and > 0.")

    raw_exposure = risk_fraction / (2.0 * atr_fraction)
    capped_exposure = min(max_exposure, raw_exposure)
    was_capped = raw_exposure > max_exposure
    note = (
        "Exposure capped at max_exposure."
        if was_capped
        else "Exposure scaled inversely to ATR volatility (sizing proxy, not a stop-loss)."
    )
    return PositionSizeAudit(
        timestamp=timestamp or datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        symbol=symbol,
        risk_fraction=risk_fraction,
        max_exposure=max_exposure,
        atr_fraction=atr_fraction,
        raw_exposure=raw_exposure,
        capped_exposure=capped_exposure,
        was_capped=was_capped,
        note=note,
    )


def generate_signal(
    probability_up: float,
    atr_fraction: float,
    cfg: EngineConfig,
    *,
    symbol: str = "UNKNOWN",
    timestamp: Optional[str] = None,
) -> Dict[str, Any]:
    """Convert calibrated/uncalibrated up-probability into a paper research decision."""
    if not math.isfinite(probability_up) or not 0.0 <= probability_up <= 1.0:
        raise ValueError(f"Invalid probability_up={probability_up!r}. Must be in [0, 1].")

    if probability_up >= cfg.confidence:
        side = 1
    elif probability_up <= (1.0 - cfg.confidence):
        side = -1
    else:
        side = 0

    if side == 0:
        if not math.isfinite(atr_fraction) or atr_fraction <= 0.0:
            raise ValueError(f"Invalid atr_fraction={atr_fraction!r}. Must be finite and > 0.")
        return {
            "action": "NO_TRADE",
            "side": 0,
            "exposure_fraction": 0.0,
            "probability_up": probability_up,
            "mode": "paper",
            "sizing_audit": None,
        }

    audit = calculate_atr_position_size(
        atr_fraction=atr_fraction,
        risk_fraction=cfg.risk_fraction,
        max_exposure=cfg.max_exposure,
        symbol=symbol,
        timestamp=timestamp,
    )
    return {
        "action": "BUY" if side == 1 else "SELL",
        "side": side,
        "exposure_fraction": audit.capped_exposure,
        "probability_up": probability_up,
        "mode": "paper",
        "sizing_audit": {
            "timestamp": audit.timestamp,
            "symbol": audit.symbol,
            "risk_fraction": audit.risk_fraction,
            "max_exposure": audit.max_exposure,
            "atr_fraction": audit.atr_fraction,
            "raw_exposure": audit.raw_exposure,
            "capped_exposure": audit.capped_exposure,
            "was_capped": audit.was_capped,
            "note": audit.note,
        },
    }


@dataclass(frozen=True)
class CircuitBreakerEvent:
    """Audit event recorded when the drawdown circuit breaker triggers or is explicitly reset."""

    event_type: str  # "TRIGGERED" | "RESET"
    timestamp: str
    peak_equity: float
    current_equity: float
    drawdown_fraction: float
    threshold_fraction: float
    reviewed_by: Optional[str] = None
    reason: Optional[str] = None


@dataclass
class DrawdownCircuitBreaker:
    """Hard peak-to-equity drawdown circuit breaker with explicit manual reset.

    Rule: equity <= peak_equity * (1 - max_drawdown)
    Once triggered, new entries remain halted until `reset()` is explicitly called
    after a risk review. Accidental automatic reactivation is impossible.
    """

    max_drawdown: float
    peak_equity: float
    current_equity: float
    halted: bool = False
    events: List[CircuitBreakerEvent] = field(default_factory=list)

    def __post_init__(self) -> None:
        if not math.isfinite(self.max_drawdown) or not (0.0 < self.max_drawdown < 1.0):
            raise ValueError(f"max_drawdown must be in (0, 1); got {self.max_drawdown!r}.")
        if not math.isfinite(self.peak_equity) or self.peak_equity <= 0.0:
            raise ValueError(f"peak_equity must be finite and > 0; got {self.peak_equity!r}.")
        if not math.isfinite(self.current_equity) or self.current_equity < 0.0:
            raise ValueError(f"current_equity must be finite and >= 0; got {self.current_equity!r}.")
        if self.current_equity > self.peak_equity:
            self.peak_equity = self.current_equity

    @property
    def current_drawdown(self) -> float:
        if self.peak_equity <= 0.0:
            return 0.0
        return max(0.0, 1.0 - (self.current_equity / self.peak_equity))

    @property
    def trigger_equity_level(self) -> float:
        return self.peak_equity * (1.0 - self.max_drawdown)

    def update(self, equity: float, *, timestamp: Optional[str] = None) -> bool:
        """Update equity and return True if breaker is halted (stays halted once triggered)."""
        if not math.isfinite(equity) or equity < 0.0:
            raise ValueError(f"equity must be finite and >= 0; got {equity!r}.")

        ts = timestamp or datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
        self.current_equity = equity

        if self.halted:
            # Never auto-reactivate even if equity recovers externally.
            return True

        if equity > self.peak_equity:
            self.peak_equity = equity

        if equity <= self.trigger_equity_level:
            self.halted = True
            self.events.append(
                CircuitBreakerEvent(
                    event_type="TRIGGERED",
                    timestamp=ts,
                    peak_equity=self.peak_equity,
                    current_equity=self.current_equity,
                    drawdown_fraction=self.current_drawdown,
                    threshold_fraction=self.max_drawdown,
                    reason=(
                        f"Hard drawdown circuit breaker triggered: equity {equity:.2f} "
                        f"<= threshold {self.trigger_equity_level:.2f} "
                        f"(peak {self.peak_equity:.2f}, max_drawdown {self.max_drawdown:.2%})."
                    ),
                )
            )
        return self.halted

    def reset(
        self,
        *,
        reviewed_by: str,
        reason: str,
        new_peak_equity: Optional[float] = None,
        timestamp: Optional[str] = None,
    ) -> CircuitBreakerEvent:
        """Explicitly reset the circuit breaker after documented risk review."""
        if not reviewed_by or not reviewed_by.strip():
            raise ValueError("reviewed_by is required to reset the drawdown circuit breaker.")
        if not reason or not reason.strip():
            raise ValueError("reason is required to reset the drawdown circuit breaker.")

        ts = timestamp or datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
        if new_peak_equity is not None:
            if not math.isfinite(new_peak_equity) or new_peak_equity <= 0.0:
                raise ValueError("new_peak_equity must be finite and > 0.")
            self.peak_equity = new_peak_equity
        else:
            self.peak_equity = max(self.current_equity, 1e-9)

        self.halted = False
        event = CircuitBreakerEvent(
            event_type="RESET",
            timestamp=ts,
            peak_equity=self.peak_equity,
            current_equity=self.current_equity,
            drawdown_fraction=self.current_drawdown,
            threshold_fraction=self.max_drawdown,
            reviewed_by=reviewed_by.strip(),
            reason=reason.strip(),
        )
        self.events.append(event)
        return event

    def snapshot(self) -> Dict[str, Any]:
        return {
            "halted": self.halted,
            "peak_equity": round(self.peak_equity, 4),
            "current_equity": round(self.current_equity, 4),
            "drawdown_fraction": round(self.current_drawdown, 6),
            "max_drawdown_threshold": self.max_drawdown,
            "trigger_equity_level": round(self.trigger_equity_level, 4),
            "events": [
                {
                    "event_type": e.event_type,
                    "timestamp": e.timestamp,
                    "peak_equity": round(e.peak_equity, 4),
                    "current_equity": round(e.current_equity, 4),
                    "drawdown_fraction": round(e.drawdown_fraction, 6),
                    "threshold_fraction": e.threshold_fraction,
                    "reviewed_by": e.reviewed_by,
                    "reason": e.reason,
                }
                for e in self.events
            ],
        }
