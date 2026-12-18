from decimal import Decimal
from typing import List

from app.services.behaviour import TradeRecord


def analyze_revenge_patterns(
    trades: List[TradeRecord],
    cooldown_minutes: int = 15,
    size_escalation_ratio: Decimal = Decimal("1.25"),
) -> dict:
    """Identify measurable post-loss escalation and rapid re-entry patterns.

    Never claims psychological intent; reports objective metrics and supporting evidence.
    """
    if len(trades) < 2:
        return {
            "status": "INSUFFICIENT_DATA",
            "total_trades_evaluated": len(trades),
            "flagged_events_count": 0,
            "avg_interval_after_loss_min": None,
            "avg_interval_after_win_min": None,
            "post_consecutive_loss_spikes": 0,
            "events": [],
            "observations": [],
        }

    ordered = sorted(trades, key=lambda t: t.exit_time)
    intervals_after_loss: List[float] = []
    intervals_after_win: List[float] = []
    events = []
    consec_losses = 0
    post_consec_spikes = 0

    for i in range(1, len(ordered)):
        prev = ordered[i - 1]
        curr = ordered[i]

        if prev.net_pnl < 0:
            consec_losses += 1
        else:
            consec_losses = 0

        if prev.trade_date != curr.trade_date:
            continue

        gap_min = round(max(0.0, (curr.entry_time - prev.exit_time).total_seconds() / 60.0), 2)
        if prev.net_pnl < 0:
            intervals_after_loss.append(gap_min)
        elif prev.net_pnl > 0:
            intervals_after_win.append(gap_min)

        size_ratio = (
            (curr.turnover / prev.turnover)
            if prev.turnover > Decimal("0")
            else Decimal("1")
        )

        is_short_interval = prev.net_pnl < 0 and gap_min <= cooldown_minutes
        is_size_escalation = prev.net_pnl < 0 and size_ratio >= size_escalation_ratio
        is_consec_loss_reentry = consec_losses >= 2 and gap_min <= cooldown_minutes

        if is_consec_loss_reentry:
            post_consec_spikes += 1

        if (is_short_interval and is_size_escalation) or is_consec_loss_reentry:
            label = (
                "Possible revenge-trading pattern"
                if (is_short_interval and is_size_escalation)
                else "Repeated high-frequency activity after losses"
            )
            events.append(
                {
                    "trade_id": curr.id,
                    "symbol": curr.symbol,
                    "trade_date": curr.trade_date.isoformat(),
                    "entry_time": curr.entry_time.isoformat(),
                    "label": label,
                    "previous_trade_net_pnl": float(round(prev.net_pnl, 2)),
                    "interval_minutes": gap_min,
                    "size_multiplier": float(round(size_ratio, 2)),
                    "consecutive_losses_before": consec_losses,
                    "current_trade_net_pnl": float(round(curr.net_pnl, 2)),
                }
            )
        elif is_short_interval:
            events.append(
                {
                    "trade_id": curr.id,
                    "symbol": curr.symbol,
                    "trade_date": curr.trade_date.isoformat(),
                    "entry_time": curr.entry_time.isoformat(),
                    "label": "Repeated high-frequency activity after losses",
                    "previous_trade_net_pnl": float(round(prev.net_pnl, 2)),
                    "interval_minutes": gap_min,
                    "size_multiplier": float(round(size_ratio, 2)),
                    "consecutive_losses_before": consec_losses,
                    "current_trade_net_pnl": float(round(curr.net_pnl, 2)),
                }
            )

    avg_loss_gap = round(sum(intervals_after_loss) / len(intervals_after_loss), 2) if intervals_after_loss else None
    avg_win_gap = round(sum(intervals_after_win) / len(intervals_after_win), 2) if intervals_after_win else None

    observations = []
    if events:
        observations.append(
            {
                "code": "POST_LOSS_PATTERN",
                "label": "Possible revenge-trading pattern",
                "evidence": f"Detected {len(events)} trade(s) entered within {cooldown_minutes} min or with escalated position size following a losing trade.",
            }
        )
    if avg_loss_gap is not None and avg_win_gap is not None and avg_loss_gap < avg_win_gap * 0.7:
        observations.append(
            {
                "code": "SHORTENED_POST_LOSS_INTERVAL",
                "label": "Shorter interval between trades after losses",
                "evidence": f"Average re-entry after a loss was {avg_loss_gap} min vs. {avg_win_gap} min after a winning trade.",
            }
        )

    return {
        "status": "OK",
        "total_trades_evaluated": len(ordered),
        "flagged_events_count": len(events),
        "avg_interval_after_loss_min": avg_loss_gap,
        "avg_interval_after_win_min": avg_win_gap,
        "post_consecutive_loss_spikes": post_consec_spikes,
        "events": events,
        "observations": observations,
    }
