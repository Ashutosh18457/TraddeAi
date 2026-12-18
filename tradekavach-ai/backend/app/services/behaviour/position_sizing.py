from decimal import Decimal, ROUND_HALF_UP
from math import sqrt
from typing import List

from app.services.behaviour import TradeRecord


def _r2(val: Decimal) -> float:
    return float(val.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def analyze_position_sizing(trades: List[TradeRecord]) -> dict:
    """Deterministic position sizing analytics using Decimal notional turnover per trade."""
    if not trades:
        return {
            "status": "INSUFFICIENT_DATA",
            "total_trades": 0,
            "avg_position_value": 0.0,
            "median_position_value": 0.0,
            "max_position_value": 0.0,
            "min_position_value": 0.0,
            "variation_cv": 0.0,
            "avg_size_after_win": None,
            "avg_size_after_loss": None,
            "post_loss_size_change_pct": None,
            "unusual_spikes": [],
        }

    ordered = sorted(trades, key=lambda t: t.exit_time)
    # Use entry notional value (turnover / 2) as position capital exposure
    sizes = [t.turnover / Decimal("2") for t in ordered]
    sorted_sizes = sorted(sizes)
    n = len(sizes)

    avg_size = sum(sizes) / Decimal(n)
    if n % 2 == 1:
        median_size = sorted_sizes[n // 2]
    else:
        median_size = (sorted_sizes[n // 2 - 1] + sorted_sizes[n // 2]) / Decimal("2")

    max_size = max(sizes)
    min_size = min(sizes)

    variance = sum((s - avg_size) ** 2 for s in sizes) / Decimal(n)
    std_dev = Decimal(str(sqrt(float(variance))))
    cv = float((std_dev / avg_size).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)) if avg_size > 0 else 0.0

    after_win_sizes: List[Decimal] = []
    after_loss_sizes: List[Decimal] = []
    for i in range(1, n):
        prev = ordered[i - 1]
        curr_size = sizes[i]
        if prev.net_pnl > 0:
            after_win_sizes.append(curr_size)
        elif prev.net_pnl < 0:
            after_loss_sizes.append(curr_size)

    avg_after_win = _r2(sum(after_win_sizes) / Decimal(len(after_win_sizes))) if after_win_sizes else None
    avg_after_loss = _r2(sum(after_loss_sizes) / Decimal(len(after_loss_sizes))) if after_loss_sizes else None

    pct_change = None
    if avg_after_win and avg_after_loss and avg_after_win > 0:
        pct_change = round(((avg_after_loss - avg_after_win) / avg_after_win) * 100, 2)

    spike_threshold = median_size * Decimal("2")
    unusual_spikes = []
    if median_size > 0:
        for idx, t in enumerate(ordered):
            sz = sizes[idx]
            if sz >= spike_threshold:
                unusual_spikes.append(
                    {
                        "trade_id": t.id,
                        "symbol": t.symbol,
                        "trade_date": t.trade_date.isoformat(),
                        "position_value": _r2(sz),
                        "median_position_value": _r2(median_size),
                        "ratio_to_median": float((sz / median_size).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)),
                        "net_pnl": _r2(t.net_pnl),
                    }
                )

    return {
        "status": "OK",
        "total_trades": n,
        "avg_position_value": _r2(avg_size),
        "median_position_value": _r2(median_size),
        "max_position_value": _r2(max_size),
        "min_position_value": _r2(min_size),
        "variation_cv": cv,
        "avg_size_after_win": avg_after_win,
        "avg_size_after_loss": avg_after_loss,
        "post_loss_size_change_pct": pct_change,
        "unusual_spikes": unusual_spikes,
    }
