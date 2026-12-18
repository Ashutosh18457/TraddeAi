from typing import List

from app.services.behaviour import TradeRecord
from app.services.behaviour.insights_engine import run_full_behaviour_analysis


def compute_behaviour_summary(
    trades: List[TradeRecord],
    journal_count: int,
    max_daily_loss_rule: float,
    max_trades_per_day_rule: int,
    max_consec_losses_rule: int,
    cooldown_minutes: int,
    language: str = "en",
) -> dict:
    """Aggregate TradingMirror AI behavioural metrics for a report period."""
    if not trades:
        return {
            "status": "NO_TRADES",
            "trades_count": 0,
            "overtrading_days": 0,
            "revenge_events_count": 0,
            "discipline_score": None,
            "discipline_confidence": "INSUFFICIENT",
            "sizing_variation_cv": None,
            "post_loss_size_change_pct": None,
            "sessions": [],
            "revenge_events": [],
        }

    full = run_full_behaviour_analysis(
        trades=trades,
        journal_count=journal_count,
        max_daily_loss_rule=max_daily_loss_rule,
        max_trades_per_day_rule=max_trades_per_day_rule,
        max_consec_losses_rule=max_consec_losses_rule,
        cooldown_minutes=cooldown_minutes,
        language=language,
    )

    return {
        "status": "OK",
        "trades_count": len(trades),
        "overtrading_days": len(full["overtrading"]["overtrading_days"]),
        "avg_trades_per_day": full["overtrading"]["avg_trades_per_day"],
        "frequency_trend": full["overtrading"]["frequency_trend"],
        "revenge_events_count": full["revenge_patterns"]["flagged_events_count"],
        "revenge_events": full["revenge_patterns"]["events"][:10],
        "discipline_score": full["discipline_score"]["score"],
        "discipline_confidence": full["discipline_score"]["confidence"],
        "sizing_variation_cv": full["position_sizing"]["variation_cv"],
        "post_loss_size_change_pct": full["position_sizing"]["post_loss_size_change_pct"],
        "sessions": full["time_analysis"]["sessions"],
    }
