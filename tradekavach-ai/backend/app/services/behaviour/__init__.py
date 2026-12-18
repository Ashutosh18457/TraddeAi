from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from typing import Optional


@dataclass(frozen=True)
class TradeRecord:
    """Normalized immutable trade record consumed by all behaviour modules."""

    id: str
    symbol: str
    segment: str
    broker_name: str
    quantity: Decimal
    turnover: Decimal
    gross_pnl: Decimal
    total_charges: Decimal
    net_pnl: Decimal
    entry_time: datetime
    exit_time: datetime
    trade_date: date
    holding_minutes: int
