from decimal import Decimal
from typing import List

from app.services.behaviour import TradeRecord
from app.services.risk import RiskAlertCandidate, RiskRuleConfig
from app.services.risk.daily_loss import evaluate_daily_loss
from app.services.risk.loss_streak import evaluate_loss_streak
from app.services.risk.position_limits import evaluate_position_limits
from app.services.risk.trade_frequency import evaluate_trade_frequency


def evaluate_risk_profile(
    trades: List[TradeRecord],
    rule: RiskRuleConfig,
    estimated_open_exposure: Decimal = Decimal("0"),
) -> dict:
    """Run all deterministic RiskKavach monitors against a user's RiskRuleConfig."""
    if not rule.is_enabled:
        return {
            "rule_id": rule.rule_id,
            "rule_name": rule.rule_name,
            "is_enabled": False,
            "overall_status": "DISABLED",
            "daily_loss": evaluate_daily_loss([], rule.max_daily_loss, rule.rule_name),
            "loss_streak": evaluate_loss_streak([], rule.max_consecutive_losses, rule.cooldown_minutes, rule.rule_name),
            "position_limits": evaluate_position_limits([], rule.max_position_value, rule.max_position_qty, rule.max_total_exposure, rule.rule_name),
            "trade_frequency": evaluate_trade_frequency([], rule.max_trades_per_day, rule.max_trades_per_hour, rule.cooldown_minutes, rule.rule_name),
            "alert_candidates": [],
            "adherence_trends": [],
        }

    daily_loss = evaluate_daily_loss(
        trades=trades,
        max_daily_loss=rule.max_daily_loss,
        rule_name=rule.rule_name,
        estimated_open_exposure=estimated_open_exposure,
    )
    loss_streak = evaluate_loss_streak(
        trades=trades,
        max_consecutive_losses=rule.max_consecutive_losses,
        cooldown_minutes=rule.cooldown_minutes,
        rule_name=rule.rule_name,
    )
    position_limits = evaluate_position_limits(
        trades=trades,
        max_position_value=rule.max_position_value,
        max_position_qty=rule.max_position_qty,
        max_total_exposure=rule.max_total_exposure,
        rule_name=rule.rule_name,
    )
    trade_frequency = evaluate_trade_frequency(
        trades=trades,
        max_trades_per_day=rule.max_trades_per_day,
        max_trades_per_hour=rule.max_trades_per_hour,
        cooldown_minutes=rule.cooldown_minutes,
        rule_name=rule.rule_name,
    )

    all_alerts: List[RiskAlertCandidate] = (
        daily_loss["alerts"]
        + loss_streak["alerts"]
        + position_limits["alerts"]
        + trade_frequency["alerts"]
    )

    statuses = [
        daily_loss["status"],
        loss_streak["status"],
        position_limits["status"],
        trade_frequency["status"],
    ]
    if rule.manual_pause_active:
        overall_status = "PAUSED"
    elif "BREACHED" in statuses:
        overall_status = "BREACHED"
    elif "WARNING" in statuses:
        overall_status = "WARNING"
    else:
        overall_status = "SAFE"

    # Daily adherence trends
    freq_breach_dates = {v["date"] for v in trade_frequency["daily_violations"]}
    pos_breach_dates = {v["date"] for v in position_limits["violations"]}
    adherence_trends = []
    for day_entry in daily_loss["daily_breakdown"]:
        d_str = day_entry["date"]
        breaches = 0
        if day_entry["status"] == "BREACHED":
            breaches += 1
        if d_str in freq_breach_dates:
            breaches += 1
        if d_str in pos_breach_dates:
            breaches += 1
        adherence_trends.append(
            {
                "date": d_str,
                "realized_net_pnl": day_entry["realized_net_pnl"],
                "remaining_allowance": day_entry["remaining_allowance"],
                "trades_count": day_entry["trades_count"],
                "rules_breached": breaches,
                "status": "BREACHED" if breaches > 0 else day_entry["status"],
            }
        )

    return {
        "rule_id": rule.rule_id,
        "rule_name": rule.rule_name,
        "is_enabled": True,
        "overall_status": overall_status,
        "daily_loss": {k: v for k, v in daily_loss.items() if k != "alerts"},
        "loss_streak": {k: v for k, v in loss_streak.items() if k != "alerts"},
        "position_limits": {k: v for k, v in position_limits.items() if k != "alerts"},
        "trade_frequency": {k: v for k, v in trade_frequency.items() if k != "alerts"},
        "alert_candidates": all_alerts,
        "adherence_trends": adherence_trends,
    }
