from collections import defaultdict, deque
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal, ROUND_HALF_UP
from typing import Dict, List, Optional

from app.services.charge_rules import resolve_fee_schedule
from app.services.parsers import ParsedFill

TWO_PLACES = Decimal("0.01")
FOUR_PLACES = Decimal("0.0001")


def _q2(val: Decimal) -> Decimal:
    return val.quantize(TWO_PLACES, rounding=ROUND_HALF_UP)


def _q4(val: Decimal) -> Decimal:
    return val.quantize(FOUR_PLACES, rounding=ROUND_HALF_UP)


@dataclass
class ChargeItem:
    charge_type: str
    amount: Decimal
    source: str  # ACTUAL_IMPORTED | ESTIMATED_RULE
    rule_version: str


@dataclass
class MatchedTrade:
    symbol: str
    segment: str
    broker_name: str
    direction: str
    quantity: Decimal
    entry_price: Decimal
    exit_price: Decimal
    entry_time: datetime
    exit_time: datetime
    trade_date: date
    holding_minutes: int
    turnover: Decimal
    gross_pnl: Decimal
    total_charges: Decimal
    net_pnl: Decimal
    breakeven_points: Decimal
    charge_source: str
    rule_version: str
    charges: List[ChargeItem]


@dataclass
class OpenLot:
    side: str
    quantity: Decimal
    price: Decimal
    executed_at: datetime
    imported_brokerage: Optional[Decimal]
    imported_statutory: Optional[Decimal]


def compute_round_trip_charges(
    segment: str,
    trade_date: date,
    quantity: Decimal,
    buy_price: Decimal,
    sell_price: Decimal,
    actual_brokerage: Optional[Decimal] = None,
    actual_statutory: Optional[Decimal] = None,
) -> tuple[Decimal, Decimal, Decimal, Decimal, str, str, List[ChargeItem]]:
    """Compute exact deterministic round-trip charges using versioned segment rules.

    Distinguishes ACTUAL_IMPORTED vs ESTIMATED_RULE vs MIXED charge provenance.
    """
    schedule = resolve_fee_schedule(trade_date)
    seg_rule = schedule.segments.get(segment) or schedule.segments["FNO_OPT"]

    buy_value = buy_price * quantity
    sell_value = sell_price * quantity
    turnover = buy_value + sell_value
    gross_pnl = (sell_price - buy_price) * quantity

    items: List[ChargeItem] = []

    if actual_brokerage is not None:
        brokerage_amt = _q4(actual_brokerage)
        brok_source = "ACTUAL_IMPORTED"
    else:
        if segment == "EQ_INTRADAY":
            buy_b = min(schedule.default_brokerage_cap, buy_value * schedule.intraday_brokerage_pct)
            sell_b = min(schedule.default_brokerage_cap, sell_value * schedule.intraday_brokerage_pct)
            brokerage_amt = _q4(buy_b + sell_b)
        elif segment == "EQ_DELIVERY":
            brokerage_amt = _q4(schedule.delivery_brokerage_flat * Decimal("2"))
        else:
            brokerage_amt = _q4(schedule.default_brokerage_cap * Decimal("2"))
        brok_source = "ESTIMATED_RULE"

    items.append(ChargeItem("BROKERAGE", brokerage_amt, brok_source, schedule.version_id))

    if actual_statutory is not None:
        stat_amt = _q4(actual_statutory)
        items.append(ChargeItem("STATUTORY_TOTAL", stat_amt, "ACTUAL_IMPORTED", schedule.version_id))
        stat_source = "ACTUAL_IMPORTED"
        total_charges = _q4(brokerage_amt + stat_amt)
    else:
        stt = _q4((sell_value * seg_rule.stt_sell_rate) + (buy_value * seg_rule.stt_buy_rate))
        exch = _q4(turnover * seg_rule.exchange_txn_rate)
        sebi = _q4(turnover * schedule.sebi_fee_rate)
        stamp = _q4(buy_value * seg_rule.stamp_buy_rate)
        gst = _q4((brokerage_amt + exch + sebi) * schedule.gst_rate)
        dp = _q4(seg_rule.dp_charge_per_sell)

        items.extend(
            [
                ChargeItem("STT", stt, "ESTIMATED_RULE", schedule.version_id),
                ChargeItem("EXCHANGE_TXN", exch, "ESTIMATED_RULE", schedule.version_id),
                ChargeItem("SEBI", sebi, "ESTIMATED_RULE", schedule.version_id),
                ChargeItem("STAMP_DUTY", stamp, "ESTIMATED_RULE", schedule.version_id),
                ChargeItem("GST", gst, "ESTIMATED_RULE", schedule.version_id),
            ]
        )
        if dp > 0:
            items.append(ChargeItem("DP_CHARGE", dp, "ESTIMATED_RULE", schedule.version_id))

        stat_source = "ESTIMATED_RULE"
        total_charges = _q4(brokerage_amt + stt + exch + sebi + stamp + gst + dp)

    if brok_source == stat_source:
        overall_source = brok_source
    else:
        overall_source = "MIXED"

    net_pnl = _q4(gross_pnl - total_charges)
    breakeven_points = _q4(total_charges / quantity) if quantity > 0 else Decimal("0")

    return (
        _q4(turnover),
        _q4(gross_pnl),
        total_charges,
        net_pnl,
        overall_source,
        schedule.version_id,
        items,
    )


def match_fills_fifo(fills: List[ParsedFill]) -> tuple[List[MatchedTrade], int]:
    """Match execution fills into closed round-trip trades using FIFO per (symbol, segment)."""
    queues: Dict[tuple[str, str], deque[OpenLot]] = defaultdict(deque)
    matched: List[MatchedTrade] = []

    for fill in fills:
        key = (fill.symbol, fill.segment)
        queue = queues[key]
        remaining = fill.quantity

        while remaining > 0 and queue and queue[0].side != fill.side:
            open_lot = queue[0]
            matched_qty = min(remaining, open_lot.quantity)
            is_long = open_lot.side == "BUY"
            buy_price = open_lot.price if is_long else fill.price
            sell_price = fill.price if is_long else open_lot.price

            actual_brok = None
            if open_lot.imported_brokerage is not None and fill.imported_brokerage is not None:
                open_ratio = matched_qty / open_lot.quantity
                fill_ratio = matched_qty / fill.quantity
                actual_brok = (open_lot.imported_brokerage * open_ratio) + (fill.imported_brokerage * fill_ratio)

            actual_stat = None
            if open_lot.imported_statutory is not None and fill.imported_statutory_charges is not None:
                open_ratio = matched_qty / open_lot.quantity
                fill_ratio = matched_qty / fill.quantity
                actual_stat = (open_lot.imported_statutory * open_ratio) + (
                    fill.imported_statutory_charges * fill_ratio
                )

            turnover, gross_pnl, total_charges, net_pnl, charge_source, rule_version, charge_items = (
                compute_round_trip_charges(
                    segment=fill.segment,
                    trade_date=fill.executed_at.date(),
                    quantity=matched_qty,
                    buy_price=buy_price,
                    sell_price=sell_price,
                    actual_brokerage=actual_brok,
                    actual_statutory=actual_stat,
                )
            )

            hold_minutes = max(0, int((fill.executed_at - open_lot.executed_at).total_seconds() // 60))
            be_pts = _q4(total_charges / matched_qty) if matched_qty > 0 else Decimal("0")

            matched.append(
                MatchedTrade(
                    symbol=fill.symbol,
                    segment=fill.segment,
                    broker_name=fill.broker_name,
                    direction="LONG" if is_long else "SHORT",
                    quantity=matched_qty,
                    entry_price=_q4(open_lot.price),
                    exit_price=_q4(fill.price),
                    entry_time=open_lot.executed_at,
                    exit_time=fill.executed_at,
                    trade_date=fill.executed_at.date(),
                    holding_minutes=hold_minutes,
                    turnover=turnover,
                    gross_pnl=gross_pnl,
                    total_charges=total_charges,
                    net_pnl=net_pnl,
                    breakeven_points=be_pts,
                    charge_source=charge_source,
                    rule_version=rule_version,
                    charges=charge_items,
                )
            )

            open_lot.quantity -= matched_qty
            remaining -= matched_qty
            if open_lot.quantity <= 0:
                queue.popleft()

        if remaining > 0:
            queue.append(
                OpenLot(
                    side=fill.side,
                    quantity=remaining,
                    price=fill.price,
                    executed_at=fill.executed_at,
                    imported_brokerage=fill.imported_brokerage,
                    imported_statutory=fill.imported_statutory_charges,
                )
            )

    open_legs_count = sum(len(q) for q in queues.values())
    matched.sort(key=lambda t: t.exit_time)
    return matched, open_legs_count


def reconcile_contract_note_totals(
    trades: List[MatchedTrade],
    stated_gross_pnl: Optional[Decimal] = None,
    stated_total_charges: Optional[Decimal] = None,
) -> dict:
    """Reconcile computed TrueProfit totals against broker contract note summary figures."""
    computed_gross = sum((t.gross_pnl for t in trades), Decimal("0"))
    computed_charges = sum((t.total_charges for t in trades), Decimal("0"))
    computed_net = sum((t.net_pnl for t in trades), Decimal("0"))

    gross_diff = _q2(computed_gross - stated_gross_pnl) if stated_gross_pnl is not None else None
    charges_diff = _q2(computed_charges - stated_total_charges) if stated_total_charges is not None else None

    return {
        "computed_gross_pnl": float(_q2(computed_gross)),
        "computed_total_charges": float(_q2(computed_charges)),
        "computed_net_pnl": float(_q2(computed_net)),
        "stated_gross_pnl": float(_q2(stated_gross_pnl)) if stated_gross_pnl is not None else None,
        "stated_total_charges": float(_q2(stated_total_charges)) if stated_total_charges is not None else None,
        "gross_discrepancy": float(gross_diff) if gross_diff is not None else None,
        "charges_discrepancy": float(charges_diff) if charges_diff is not None else None,
        "reconciled": (
            (gross_diff is None or abs(gross_diff) <= Decimal("1.00"))
            and (charges_diff is None or abs(charges_diff) <= Decimal("5.00"))
        ),
    }
