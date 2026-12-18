from typing import List

from app.services.behaviour import TradeRecord
from app.services.risk import RiskAlertCandidate


def evaluate_loss_streak(
    trades: List[TradeRecord],
    max_consecutive_losses: int,
    cooldown_minutes: int,
    rule_name: str,
) -> dict:
    """Detect consecutive losing streaks and flag cooldown reminders when threshold is reached."""
    if not trades:
        return {
            "status": "SAFE",
            "current_loss_streak": 0,
            "max_loss_streak": 0,
            "threshold": max_consecutive_losses,
            "cooldown_recommended": False,
            "streak_breaches": [],
            "alerts": [],
        }

    ordered = sorted(trades, key=lambda t: t.exit_time)
    current_streak = 0
    max_streak = 0
    streak_ids: List[str] = []
    breaches = []
    alerts: List[RiskAlertCandidate] = []

    for t in ordered:
        if t.net_pnl < 0:
            current_streak += 1
            streak_ids.append(t.id)
            if current_streak > max_streak:
                max_streak = current_streak
            if current_streak == max_consecutive_losses:
                breaches.append(
                    {
                        "date": t.trade_date.isoformat(),
                        "streak_length": current_streak,
                        "last_trade_id": t.id,
                        "symbol": t.symbol,
                    }
                )
                alerts.append(
                    RiskAlertCandidate(
                        dedupe_key=f"LOSS_STREAK::{t.trade_date.isoformat()}::{t.id}::{max_consecutive_losses}",
                        rule_code="CONSECUTIVE_LOSS",
                        triggered_rule=f"{rule_name} — Consecutive Loss Streak",
                        actual_value=f"{current_streak} consecutive losses",
                        configured_threshold=f"{max_consecutive_losses} losses",
                        severity="CRITICAL",
                        supporting_trade_refs=list(streak_ids),
                        event_date=t.trade_date,
                        message=(
                            f"Reached {current_streak} consecutive losing trades ending with {t.symbol}. "
                            f"A {cooldown_minutes}-minute cooldown pause is recommended."
                        ),
                    )
                )
        else:
            current_streak = 0
            streak_ids = []

    status = "BREACHED" if max_streak >= max_consecutive_losses else ("WARNING" if current_streak == max(1, max_consecutive_losses - 1) else "SAFE")
    return {
        "status": status,
        "current_loss_streak": current_streak,
        "max_loss_streak": max_streak,
        "threshold": max_consecutive_losses,
        "cooldown_recommended": current_streak >= max_consecutive_losses,
        "cooldown_minutes": cooldown_minutes,
        "streak_breaches": breaches,
        "alerts": alerts,
    }
