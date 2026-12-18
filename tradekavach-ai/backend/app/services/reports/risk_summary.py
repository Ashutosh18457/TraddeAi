from typing import List

from app.models.entities import CooldownSession, RiskAlert
from app.services.behaviour import TradeRecord
from app.services.risk import RiskRuleConfig
from app.services.risk.risk_engine import evaluate_risk_profile


def compute_risk_summary(
    trades: List[TradeRecord],
    rule_cfg: RiskRuleConfig,
    alerts: List[RiskAlert],
    cooldowns: List[CooldownSession],
) -> dict:
    """Aggregate RiskKavach monitoring results for the report period."""
    if not trades and not alerts and not cooldowns:
        return {
            "status": "NO_DATA",
            "overall_status": "SAFE",
            "daily_loss_limit_used_pct": 0.0,
            "daily_loss_violations": 0,
            "max_consecutive_losses": 0,
            "position_violations_count": 0,
            "alerts_count": 0,
            "open_alerts_count": 0,
            "cooldown_sessions_count": 0,
            "adherence_trends": [],
        }

    eval_res = evaluate_risk_profile(trades=trades, rule=rule_cfg)
    open_alerts = sum(1 for a in alerts if a.resolution_status == "OPEN")

    return {
        "status": "OK",
        "overall_status": eval_res["overall_status"],
        "daily_loss_limit_used_pct": eval_res["daily_loss"]["loss_limit_used_pct"],
        "daily_loss_violations": eval_res["daily_loss"]["violations_count"],
        "max_consecutive_losses": eval_res["loss_streak"]["max_loss_streak"],
        "position_violations_count": len(eval_res["position_limits"]["violations"]),
        "max_observed_exposure": eval_res["position_limits"]["max_daily_exposure"],
        "alerts_count": len(alerts),
        "open_alerts_count": open_alerts,
        "cooldown_sessions_count": len(cooldowns),
        "adherence_trends": eval_res["adherence_trends"],
    }
