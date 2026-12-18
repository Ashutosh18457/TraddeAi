"""Peak-to-equity drawdown circuit breaker integrated with RiskKavach."""

from __future__ import annotations

from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Any, Dict, List, Optional

from app.services.behaviour import TradeRecord
from app.services.risk import RiskAlertCandidate


def evaluate_drawdown_circuit_breaker(
    *,
    trades: List[TradeRecord],
    initial_equity: Decimal = Decimal("100000"),
    max_drawdown_pct: float = 0.10,
    already_halted: bool = False,
    rule_name: str = "Default Rule",
) -> Dict[str, Any]:
    """Evaluate rolling peak-to-equity drawdown against `equity <= peak_equity * (1 - max_drawdown)`.

    Once triggered (or if `already_halted=True`), stays HALTED and preserves all trade records.
    Requires explicit external reset after risk review — never auto-reactivates.
    """
    if initial_equity <= Decimal("0"):
        raise ValueError("initial_equity must be > 0.")
    if not (0.0 < max_drawdown_pct < 1.0):
        raise ValueError("max_drawdown_pct must be strictly between 0 and 1.")

    sorted_trades = sorted(trades, key=lambda t: (t.exit_time, t.id))
    equity = float(initial_equity)
    peak_equity = equity
    halted = already_halted
    trigger_record: Optional[Dict[str, Any]] = None
    curve: List[Dict[str, Any]] = []
    alerts: List[RiskAlertCandidate] = []

    for tr in sorted_trades:
        equity += float(tr.net_pnl)
        if equity > peak_equity and not halted:
            peak_equity = equity

        threshold_equity = peak_equity * (1.0 - max_drawdown_pct)
        dd_fraction = max(0.0, 1.0 - (equity / peak_equity)) if peak_equity > 0 else 0.0

        if not halted and equity <= threshold_equity:
            halted = True
            trigger_record = {
                "trade_id": tr.id,
                "triggered_at": tr.exit_time.isoformat(),
                "peak_equity": round(peak_equity, 2),
                "equity_at_trigger": round(equity, 2),
                "drawdown_fraction": round(dd_fraction, 6),
                "threshold_equity": round(threshold_equity, 2),
                "max_drawdown_pct": max_drawdown_pct,
            }
            alerts.append(
                RiskAlertCandidate(
                    dedupe_key=f"DRAWDOWN_BREAKER:{tr.trade_date.isoformat()}",
                    rule_code="DRAWDOWN_CIRCUIT_BREAKER",
                    triggered_rule=rule_name,
                    actual_value=f"{dd_fraction * 100:.2f}%",
                    configured_threshold=f"{max_drawdown_pct * 100:.2f}%",
                    severity="CRITICAL",
                    supporting_trade_refs=[tr.id],
                    event_date=tr.trade_date,
                    message=(
                        f"Peak-to-equity drawdown circuit breaker triggered on {tr.symbol}: "
                        f"equity {equity:.2f} <= threshold {threshold_equity:.2f} "
                        f"(peak {peak_equity:.2f}). New entries halted pending explicit reset."
                    ),
                )
            )

        curve.append(
            {
                "trade_id": tr.id,
                "exit_time": tr.exit_time.isoformat(),
                "equity": round(equity, 2),
                "peak_equity": round(peak_equity, 2),
                "drawdown_fraction": round(dd_fraction, 6),
                "halted": halted,
            }
        )

    final_dd = max(0.0, 1.0 - (equity / peak_equity)) if peak_equity > 0 else 0.0
    threshold_now = peak_equity * (1.0 - max_drawdown_pct)
    if halted:
        status = "BREACHED"
    elif final_dd >= max_drawdown_pct * 0.8:
        status = "WARNING"
    else:
        status = "SAFE"

    return {
        "status": status,
        "halted": halted,
        "requires_explicit_reset": halted,
        "initial_equity": round(float(initial_equity), 2),
        "peak_equity": round(peak_equity, 2),
        "current_equity": round(equity, 2),
        "drawdown_fraction": round(final_dd, 6),
        "max_drawdown_pct": max_drawdown_pct,
        "trigger_equity_level": round(threshold_now, 2),
        "trigger_record": trigger_record,
        "trades_preserved": len(sorted_trades),
        "equity_curve": curve,
        "alerts": alerts,
        "rule_name": rule_name,
        "evaluated_at": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
    }
