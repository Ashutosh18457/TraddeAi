from collections import defaultdict
from decimal import Decimal, ROUND_HALF_UP
from typing import Dict, List

from app.services.behaviour import TradeRecord

WEEKDAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]


def _r2(val: Decimal) -> float:
    return float(val.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def _session_label(hour: int, minute: int) -> str:
    mins = hour * 60 + minute
    if 9 * 60 + 15 <= mins < 11 * 60:
        return "Morning Open (09:15-11:00)"
    if 11 * 60 <= mins < 13 * 60 + 30:
        return "Midday Session (11:00-13:30)"
    if 13 * 60 + 30 <= mins <= 15 * 60 + 30:
        return "Closing Session (13:30-15:30)"
    return "Extended / Off-Hours"


def analyze_time_performance(trades: List[TradeRecord]) -> dict:
    """Analyze P&L, frequency, and win rate by hour, day, weekday, and market session."""
    if not trades:
        return {
            "status": "INSUFFICIENT_DATA",
            "hourly": [],
            "daily": [],
            "weekday": [],
            "sessions": [],
        }

    hourly_map: Dict[int, List[TradeRecord]] = defaultdict(list)
    daily_map: Dict[str, List[TradeRecord]] = defaultdict(list)
    weekday_map: Dict[int, List[TradeRecord]] = defaultdict(list)
    session_map: Dict[str, List[TradeRecord]] = defaultdict(list)

    for t in trades:
        hourly_map[t.entry_time.hour].append(t)
        daily_map[t.trade_date.isoformat()].append(t)
        weekday_map[t.trade_date.weekday()].append(t)
        session_map[_session_label(t.entry_time.hour, t.entry_time.minute)].append(t)

    def _agg(label: str, group: List[TradeRecord]) -> dict:
        wins = sum(1 for x in group if x.net_pnl > 0)
        gross = sum((x.gross_pnl for x in group), Decimal("0"))
        charges = sum((x.total_charges for x in group), Decimal("0"))
        net = sum((x.net_pnl for x in group), Decimal("0"))
        return {
            "bucket": label,
            "trades": len(group),
            "wins": wins,
            "win_rate": round((wins / len(group)) * 100, 2),
            "gross_pnl": _r2(gross),
            "charges": _r2(charges),
            "net_pnl": _r2(net),
        }

    hourly = [_agg(f"{h:02d}:00-{h:02d}:59", hourly_map[h]) for h in sorted(hourly_map.keys())]
    daily = [_agg(d, daily_map[d]) for d in sorted(daily_map.keys())]
    weekday = [_agg(WEEKDAYS[w], weekday_map[w]) for w in sorted(weekday_map.keys())]

    session_order = [
        "Morning Open (09:15-11:00)",
        "Midday Session (11:00-13:30)",
        "Closing Session (13:30-15:30)",
        "Extended / Off-Hours",
    ]
    sessions = [_agg(s, session_map[s]) for s in session_order if s in session_map]

    return {
        "status": "OK",
        "hourly": hourly,
        "daily": daily,
        "weekday": weekday,
        "sessions": sessions,
    }
