from collections import defaultdict
from datetime import date
from decimal import Decimal, ROUND_HALF_UP
from typing import Dict, List, Optional

from app.services.behaviour import TradeRecord
from app.services.risk import RiskAlertCandidate

TWO = Decimal("0.01")


def _r2(val: Decimal) -> Decimal:
    return val.quantize(TWO, rounding=ROUND_HALF_UP)


def evaluate_daily_loss(
    trades: List[TradeRecord],
    max_daily_loss: Decimal,
    rule_name: str,
    estimated_open_exposure: Decimal = Decimal("0"),
    target_date: Optional[date] = None,
) -> dict:
    """Evaluate daily realized Net P&L against user-defined daily maximum loss using Decimal."""
    limit = abs(max_daily_loss)
    if not trades:
        return {
            "status": "SAFE",
            "latest_date": target_date.isoformat() if target_date else None,
            "daily_realized_net_pnl": 0.0,
            "estimated_open_exposure": float(_r2(estimated_open_exposure)),
            "remaining_loss_allowance": float(_r2(limit)),
            "loss_limit_used_pct": 0.0,
            "violations_count": 0,
            "daily_breakdown": [],
            "alerts": [],
        }

    by_day: Dict[date, List[TradeRecord]] = defaultdict(list)
    for t in trades:
        by_day[t.trade_date].append(t)

    daily_breakdown = []
    alerts: List[RiskAlertCandidate] = []
    violations_count = 0

    for day in sorted(by_day.keys()):
        day_trades = by_day[day]
        day_net = _r2(sum((t.net_pnl for t in day_trades), Decimal("0")))
        loss_amount = _r2(max(Decimal("0"), -day_net))
        remaining = _r2(max(Decimal("0"), limit - loss_amount))
        used_pct = float(_r2((loss_amount / limit) * Decimal("100"))) if limit > 0 else 0.0

        day_status = "SAFE"
        if limit > 0 and loss_amount >= limit:
            day_status = "BREACHED"
            violations_count += 1
            alerts.append(
                RiskAlertCandidate(
                    dedupe_key=f"DAILY_LOSS::{day.isoformat()}::{limit}",
                    rule_code="DAILY_LOSS",
                    triggered_rule=f"{rule_name} — Daily Loss Limit",
                    actual_value=f"-INR {loss_amount}",
                    configured_threshold=f"-INR {limit}",
                    severity="CRITICAL",
                    supporting_trade_refs=[t.id for t in day_trades if t.net_pnl < 0],
                    event_date=day,
                    message=f"Daily realized net loss (INR {loss_amount}) reached/exceeded limit (INR {limit}) on {day.isoformat()}.",
                )
            )
        elif limit > 0 and used_pct >= 75.0:
            day_status = "WARNING"
            alerts.append(
                RiskAlertCandidate(
                    dedupe_key=f"DAILY_LOSS_WARN::{day.isoformat()}::{limit}",
                    rule_code="DAILY_LOSS",
                    triggered_rule=f"{rule_name} — Daily Loss Warning (75%+)",
                    actual_value=f"-INR {loss_amount} ({used_pct}%)",
                    configured_threshold=f"-INR {limit}",
                    severity="WARNING",
                    supporting_trade_refs=[t.id for t in day_trades if t.net_pnl < 0],
                    event_date=day,
                    message=f"Daily realized net loss reached {used_pct}% of configured INR {limit} allowance on {day.isoformat()}.",
                )
            )

        daily_breakdown.append(
            {
                "date": day.isoformat(),
                "trades_count": len(day_trades),
                "realized_net_pnl": float(day_net),
                "remaining_allowance": float(remaining),
                "used_pct": used_pct,
                "status": day_status,
            }
        )

    latest = daily_breakdown[-1]
    if target_date:
        matching = [d for d in daily_breakdown if d["date"] == target_date.isoformat()]
        if matching:
            latest = matching[0]

    return {
        "status": latest["status"],
        "latest_date": latest["date"],
        "daily_realized_net_pnl": latest["realized_net_pnl"],
        "estimated_open_exposure": float(_r2(estimated_open_exposure)),
        "remaining_loss_allowance": latest["remaining_allowance"],
        "loss_limit_used_pct": latest["used_pct"],
        "violations_count": violations_count,
        "daily_breakdown": daily_breakdown,
        "alerts": alerts,
    }
