from decimal import Decimal, ROUND_HALF_UP
from typing import List

from app.services.behaviour import TradeRecord


def _r2(val: Decimal) -> float:
    return float(val.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def analyze_win_loss(trades: List[TradeRecord]) -> dict:
    """Winning vs. losing analytics based on FIFO-matched closed trades evaluated on Net P&L."""
    methodology = (
        "Closed round-trip trades are matched FIFO per (symbol, segment) and evaluated on Net P&L after all brokerage and statutory charges."
    )
    if not trades:
        return {
            "status": "INSUFFICIENT_DATA",
            "methodology": methodology,
            "total_trades": 0,
            "winning_trades": 0,
            "losing_trades": 0,
            "breakeven_trades": 0,
            "win_rate": 0.0,
            "avg_win": 0.0,
            "avg_loss": 0.0,
            "profit_factor": None,
            "total_profit": 0.0,
            "total_loss": 0.0,
            "largest_win": 0.0,
            "largest_loss": 0.0,
            "max_consecutive_wins": 0,
            "max_consecutive_losses": 0,
        }

    ordered = sorted(trades, key=lambda t: t.exit_time)
    wins = [t.net_pnl for t in ordered if t.net_pnl > 0]
    losses = [t.net_pnl for t in ordered if t.net_pnl < 0]
    breakevens = [t.net_pnl for t in ordered if t.net_pnl == 0]

    total_profit = sum(wins, Decimal("0"))
    total_loss = sum(losses, Decimal("0"))  # negative or zero

    avg_win = _r2(total_profit / Decimal(len(wins))) if wins else 0.0
    avg_loss = _r2(total_loss / Decimal(len(losses))) if losses else 0.0
    profit_factor = (
        float((total_profit / abs(total_loss)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))
        if total_loss < 0
        else None
    )

    cur_wins = 0
    max_wins = 0
    cur_losses = 0
    max_losses = 0
    for t in ordered:
        if t.net_pnl > 0:
            cur_wins += 1
            cur_losses = 0
            max_wins = max(max_wins, cur_wins)
        elif t.net_pnl < 0:
            cur_losses += 1
            cur_wins = 0
            max_losses = max(max_losses, cur_losses)
        else:
            cur_wins = 0
            cur_losses = 0

    return {
        "status": "OK",
        "methodology": methodology,
        "total_trades": len(ordered),
        "winning_trades": len(wins),
        "losing_trades": len(losses),
        "breakeven_trades": len(breakevens),
        "win_rate": round((len(wins) / len(ordered)) * 100, 2),
        "avg_win": avg_win,
        "avg_loss": avg_loss,
        "profit_factor": profit_factor,
        "total_profit": _r2(total_profit),
        "total_loss": _r2(total_loss),
        "largest_win": _r2(max(wins)) if wins else 0.0,
        "largest_loss": _r2(min(losses)) if losses else 0.0,
        "max_consecutive_wins": max_wins,
        "max_consecutive_losses": max_losses,
    }
