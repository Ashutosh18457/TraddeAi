from typing import List

from app.services.behaviour import TradeRecord
from app.services.reports.performance_analysis import compute_performance_analysis


def build_weekly_comparison(current_perf: dict, prior_trades: List[TradeRecord]) -> dict:
    """Compute Week-over-Week comparison ONLY when genuine prior-week trades exist."""
    if not prior_trades:
        return {
            "available": False,
            "comparison_type": "WEEK_OVER_WEEK",
            "note": "Insufficient historical data for prior week comparison.",
        }

    prev = compute_performance_analysis(prior_trades)
    return {
        "available": True,
        "comparison_type": "WEEK_OVER_WEEK",
        "previous_trades": prev["total_trades"],
        "previous_net_pnl": prev["net_pnl"],
        "net_pnl_change": round(current_perf["net_pnl"] - prev["net_pnl"], 2),
        "win_rate_change_pct": round(current_perf["win_rate"] - prev["win_rate"], 2),
        "trade_count_change": current_perf["total_trades"] - prev["total_trades"],
    }
