from collections import defaultdict
from statistics import median
from typing import Dict, List

from app.services.behaviour import TradeRecord


def analyze_overtrading(
    trades: List[TradeRecord],
    max_trades_per_day_rule: int = 10,
) -> dict:
    """Detect high-frequency trading spikes relative to user's baseline and daily rule."""
    if not trades:
        return {
            "status": "INSUFFICIENT_DATA",
            "total_trades": 0,
            "active_days": 0,
            "avg_trades_per_day": 0.0,
            "median_trades_per_day": 0.0,
            "max_trades_in_a_day": 0,
            "avg_trades_per_active_hour": 0.0,
            "avg_minutes_between_trades": None,
            "frequency_trend": "INSUFFICIENT_DATA",
            "overtrading_days": [],
            "daily_counts": [],
            "observations": [],
        }

    ordered = sorted(trades, key=lambda t: t.entry_time)
    by_day: Dict[str, List[TradeRecord]] = defaultdict(list)
    by_hour_slot: Dict[str, int] = defaultdict(int)

    for t in ordered:
        day_key = t.trade_date.isoformat()
        by_day[day_key].append(t)
        hour_key = f"{day_key} {t.entry_time.hour:02d}:00"
        by_hour_slot[hour_key] += 1

    day_counts_list = [len(v) for v in by_day.values()]
    active_days = len(by_day)
    avg_per_day = round(len(ordered) / active_days, 2)
    med_per_day = float(median(day_counts_list))
    max_in_day = max(day_counts_list)
    avg_per_hour = round(len(ordered) / max(1, len(by_hour_slot)), 2)

    # Same-day inter-trade intervals
    intervals_min: List[float] = []
    for day_trades in by_day.values():
        day_sorted = sorted(day_trades, key=lambda t: t.entry_time)
        for i in range(1, len(day_sorted)):
            gap_sec = (day_sorted[i].entry_time - day_sorted[i - 1].exit_time).total_seconds()
            intervals_min.append(max(0.0, gap_sec / 60.0))

    avg_interval = round(sum(intervals_min) / len(intervals_min), 2) if intervals_min else None

    # Baseline comparison threshold: either rule limit or 1.5x user's median (whichever catches spike cleanly)
    baseline_threshold = max(max_trades_per_day_rule, round(med_per_day * 1.5, 2)) if active_days >= 3 else max_trades_per_day_rule

    overtrading_days = []
    daily_counts = []
    for day_key in sorted(by_day.keys()):
        day_trades = by_day[day_key]
        cnt = len(day_trades)
        net_sum = float(sum(t.net_pnl for t in day_trades))
        flagged = cnt > baseline_threshold or cnt > max_trades_per_day_rule
        daily_counts.append({"date": day_key, "trades": cnt, "net_pnl": round(net_sum, 2), "flagged": flagged})
        if flagged:
            overtrading_days.append(
                {
                    "date": day_key,
                    "trades_count": cnt,
                    "baseline_median": med_per_day,
                    "rule_limit": max_trades_per_day_rule,
                    "net_pnl": round(net_sum, 2),
                }
            )

    # Frequency trend across active days
    trend = "STABLE"
    if len(daily_counts) >= 4:
        mid = len(daily_counts) // 2
        first_avg = sum(d["trades"] for d in daily_counts[:mid]) / mid
        second_avg = sum(d["trades"] for d in daily_counts[mid:]) / (len(daily_counts) - mid)
        if second_avg >= first_avg * 1.25:
            trend = "INCREASING"
        elif second_avg <= first_avg * 0.75:
            trend = "DECREASING"

    observations = []
    if overtrading_days:
        observations.append(
            {
                "code": "OVERTRADING_FREQUENCY_SPIKE",
                "label": "Elevated trading frequency compared with baseline/rule",
                "evidence": f"{len(overtrading_days)} day(s) exceeded threshold ({max_trades_per_day_rule} rule / {baseline_threshold} baseline).",
            }
        )

    return {
        "status": "OK",
        "total_trades": len(ordered),
        "active_days": active_days,
        "avg_trades_per_day": avg_per_day,
        "median_trades_per_day": med_per_day,
        "max_trades_in_a_day": max_in_day,
        "avg_trades_per_active_hour": avg_per_hour,
        "avg_minutes_between_trades": avg_interval,
        "frequency_trend": trend,
        "overtrading_days": overtrading_days,
        "daily_counts": daily_counts,
        "observations": observations,
    }
