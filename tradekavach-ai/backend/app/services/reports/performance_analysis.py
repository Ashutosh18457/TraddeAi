from collections import defaultdict
from decimal import Decimal, ROUND_HALF_UP
from typing import Dict, List

from app.services.behaviour import TradeRecord

TWO = Decimal("0.01")


def _r2(val: Decimal) -> float:
    return float(val.quantize(TWO, rounding=ROUND_HALF_UP))


def compute_performance_analysis(trades: List[TradeRecord]) -> dict:
    """Compute exact Decimal P&L metrics, instrument/segment breakdowns, and best/worst days.

    Clearly distinguishes unavailable unrealized P&L (None) from zero.
    """
    if not trades:
        return {
            "status": "NO_TRADES",
            "total_trades": 0,
            "gross_pnl": 0.0,
            "total_charges": 0.0,
            "net_pnl": 0.0,
            "realized_pnl": 0.0,
            "unrealized_pnl": None,
            "unrealized_pnl_note": "Unavailable: live mark-to-market prices for open positions are not connected.",
            "winning_trades": 0,
            "losing_trades": 0,
            "breakeven_trades": 0,
            "win_rate": 0.0,
            "avg_profit_per_win": None,
            "avg_loss_per_loss": None,
            "largest_win": None,
            "largest_loss": None,
            "daily_breakdown": [],
            "best_day": None,
            "worst_day": None,
            "instrument_performance": [],
            "segment_performance": [],
        }

    gross = sum((t.gross_pnl for t in trades), Decimal("0"))
    charges = sum((t.total_charges for t in trades), Decimal("0"))
    net = sum((t.net_pnl for t in trades), Decimal("0"))

    wins = [t.net_pnl for t in trades if t.net_pnl > 0]
    losses = [t.net_pnl for t in trades if t.net_pnl < 0]
    breakevens = [t.net_pnl for t in trades if t.net_pnl == 0]

    by_day: Dict[str, List[TradeRecord]] = defaultdict(list)
    by_sym: Dict[str, List[TradeRecord]] = defaultdict(list)
    by_seg: Dict[str, List[TradeRecord]] = defaultdict(list)

    for t in trades:
        by_day[t.trade_date.isoformat()].append(t)
        by_sym[t.symbol].append(t)
        by_seg[t.segment].append(t)

    daily_breakdown = []
    for d in sorted(by_day.keys()):
        grp = by_day[d]
        d_gross = sum((x.gross_pnl for x in grp), Decimal("0"))
        d_chg = sum((x.total_charges for x in grp), Decimal("0"))
        d_net = sum((x.net_pnl for x in grp), Decimal("0"))
        d_wins = sum(1 for x in grp if x.net_pnl > 0)
        daily_breakdown.append(
            {
                "date": d,
                "trades": len(grp),
                "win_rate": round((d_wins / len(grp)) * 100, 2),
                "gross_pnl": _r2(d_gross),
                "charges": _r2(d_chg),
                "net_pnl": _r2(d_net),
            }
        )

    best_day = max(daily_breakdown, key=lambda x: x["net_pnl"]) if daily_breakdown else None
    worst_day = min(daily_breakdown, key=lambda x: x["net_pnl"]) if daily_breakdown else None

    def _group_rows(mapping: Dict[str, List[TradeRecord]], key_name: str) -> List[dict]:
        rows = []
        for k, grp in mapping.items():
            g = sum((x.gross_pnl for x in grp), Decimal("0"))
            c = sum((x.total_charges for x in grp), Decimal("0"))
            n = sum((x.net_pnl for x in grp), Decimal("0"))
            w = sum(1 for x in grp if x.net_pnl > 0)
            rows.append(
                {
                    key_name: k,
                    "trades": len(grp),
                    "win_rate": round((w / len(grp)) * 100, 2),
                    "gross_pnl": _r2(g),
                    "charges": _r2(c),
                    "net_pnl": _r2(n),
                }
            )
        rows.sort(key=lambda r: r["net_pnl"], reverse=True)
        return rows

    return {
        "status": "OK",
        "total_trades": len(trades),
        "gross_pnl": _r2(gross),
        "total_charges": _r2(charges),
        "net_pnl": _r2(net),
        "realized_pnl": _r2(net),
        "unrealized_pnl": None,
        "unrealized_pnl_note": "Unavailable: live mark-to-market prices for open positions are not connected.",
        "winning_trades": len(wins),
        "losing_trades": len(losses),
        "breakeven_trades": len(breakevens),
        "win_rate": round((len(wins) / len(trades)) * 100, 2),
        "avg_profit_per_win": _r2(sum(wins, Decimal("0")) / Decimal(len(wins))) if wins else None,
        "avg_loss_per_loss": _r2(sum(losses, Decimal("0")) / Decimal(len(losses))) if losses else None,
        "largest_win": _r2(max(wins)) if wins else None,
        "largest_loss": _r2(min(losses)) if losses else None,
        "daily_breakdown": daily_breakdown,
        "best_day": best_day,
        "worst_day": worst_day,
        "instrument_performance": _group_rows(by_sym, "symbol"),
        "segment_performance": _group_rows(by_seg, "segment"),
    }
