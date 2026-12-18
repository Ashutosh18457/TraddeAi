from collections import defaultdict
from typing import Dict, List

from app.services.behaviour import TradeRecord
from app.services.risk import RiskAlertCandidate


def evaluate_trade_frequency(
    trades: List[TradeRecord],
    max_trades_per_day: int,
    max_trades_per_hour: int,
    cooldown_minutes: int,
    rule_name: str,
) -> dict:
    """Monitor daily/hourly trade counts and rapid re-entry after losses."""
    if not trades:
        return {
            "status": "SAFE",
            "max_trades_day_observed": 0,
            "max_trades_hour_observed": 0,
            "rapid_post_loss_count": 0,
            "daily_violations": [],
            "hourly_violations": [],
            "alerts": [],
        }

    ordered = sorted(trades, key=lambda t: t.entry_time)
    by_day: Dict = defaultdict(list)
    by_hour: Dict = defaultdict(list)

    for t in ordered:
        by_day[t.trade_date].append(t)
        hour_key = (t.trade_date, t.entry_time.hour)
        by_hour[hour_key].append(t)

    daily_violations = []
    hourly_violations = []
    alerts: List[RiskAlertCandidate] = []
    max_day_obs = 0
    max_hour_obs = 0

    for day, d_trades in sorted(by_day.items()):
        cnt = len(d_trades)
        if cnt > max_day_obs:
            max_day_obs = cnt
        if cnt > max_trades_per_day:
            daily_violations.append({"date": day.isoformat(), "trades": cnt, "limit": max_trades_per_day})
            alerts.append(
                RiskAlertCandidate(
                    dedupe_key=f"FREQ_DAY::{day.isoformat()}::{max_trades_per_day}",
                    rule_code="TRADE_FREQUENCY",
                    triggered_rule=f"{rule_name} — Max Trades Per Day",
                    actual_value=f"{cnt} trades",
                    configured_threshold=f"{max_trades_per_day} trades/day",
                    severity="CRITICAL",
                    supporting_trade_refs=[t.id for t in d_trades],
                    event_date=day,
                    message=f"Executed {cnt} trades on {day.isoformat()}, exceeding limit of {max_trades_per_day}.",
                )
            )

    for (day, hour), h_trades in sorted(by_hour.items()):
        cnt = len(h_trades)
        if cnt > max_hour_obs:
            max_hour_obs = cnt
        if cnt > max_trades_per_hour:
            hourly_violations.append({"date": day.isoformat(), "hour": f"{hour:02d}:00", "trades": cnt, "limit": max_trades_per_hour})
            alerts.append(
                RiskAlertCandidate(
                    dedupe_key=f"FREQ_HR::{day.isoformat()}::{hour}::{max_trades_per_hour}",
                    rule_code="TRADE_FREQUENCY",
                    triggered_rule=f"{rule_name} — Max Trades Per Hour",
                    actual_value=f"{cnt} trades in {hour:02d}:00h",
                    configured_threshold=f"{max_trades_per_hour} trades/hour",
                    severity="WARNING",
                    supporting_trade_refs=[t.id for t in h_trades],
                    event_date=day,
                    message=f"Executed {cnt} trades during {hour:02d}:00 hour on {day.isoformat()}, exceeding hourly threshold {max_trades_per_hour}.",
                )
            )

    rapid_post_loss = 0
    for i in range(1, len(ordered)):
        prev = ordered[i - 1]
        curr = ordered[i]
        if prev.trade_date == curr.trade_date and prev.net_pnl < 0:
            gap_min = (curr.entry_time - prev.exit_time).total_seconds() / 60.0
            if gap_min <= cooldown_minutes:
                rapid_post_loss += 1

    status = "BREACHED" if daily_violations else ("WARNING" if (hourly_violations or rapid_post_loss > 0) else "SAFE")
    return {
        "status": status,
        "max_trades_day_observed": max_day_obs,
        "max_trades_hour_observed": max_hour_obs,
        "rapid_post_loss_count": rapid_post_loss,
        "daily_violations": daily_violations,
        "hourly_violations": hourly_violations,
        "alerts": alerts,
    }
