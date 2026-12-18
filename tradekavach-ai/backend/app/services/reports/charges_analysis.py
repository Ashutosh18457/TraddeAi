from collections import defaultdict
from decimal import Decimal, ROUND_HALF_UP
from typing import List

from app.models.entities import Charge, ExecutedTrade

TWO = Decimal("0.01")


def _r2(val: Decimal) -> float:
    return float(val.quantize(TWO, rounding=ROUND_HALF_UP))


def compute_charges_analysis(
    executed_trades: List[ExecutedTrade],
    charge_rows: List[Charge],
) -> dict:
    """Compute deterministic itemized charges leakage and provenance breakdown."""
    if not executed_trades:
        return {
            "status": "NO_TRADES",
            "total_charges": 0.0,
            "gross_pnl": 0.0,
            "net_pnl": 0.0,
            "charges_pct_of_gross": None,
            "charges_pct_of_turnover": None,
            "itemized": {},
            "provenance": {},
        }

    gross = sum((Decimal(t.gross_pnl) for t in executed_trades), Decimal("0"))
    charges = sum((Decimal(t.total_charges) for t in executed_trades), Decimal("0"))
    net = sum((Decimal(t.net_pnl) for t in executed_trades), Decimal("0"))
    turnover = sum((Decimal(t.turnover) for t in executed_trades), Decimal("0"))

    itemized: dict[str, Decimal] = defaultdict(Decimal)
    for c in charge_rows:
        itemized[c.charge_type] += Decimal(c.amount)

    provenance: dict[str, int] = defaultdict(int)
    for t in executed_trades:
        provenance[t.charge_source] += 1

    pct_gross = float(((charges / gross) * Decimal("100")).quantize(TWO, rounding=ROUND_HALF_UP)) if gross > 0 else None
    pct_turnover = float(((charges / turnover) * Decimal("100")).quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)) if turnover > 0 else None

    return {
        "status": "OK",
        "total_charges": _r2(charges),
        "gross_pnl": _r2(gross),
        "net_pnl": _r2(net),
        "charges_pct_of_gross": pct_gross,
        "charges_pct_of_turnover": pct_turnover,
        "itemized": {k: _r2(v) for k, v in itemized.items()},
        "provenance": dict(provenance),
    }
