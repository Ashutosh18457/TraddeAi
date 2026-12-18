from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Dict


@dataclass(frozen=True)
class SegmentFeeRule:
    segment: str
    stt_buy_rate: Decimal
    stt_sell_rate: Decimal
    exchange_txn_rate: Decimal
    stamp_buy_rate: Decimal
    dp_charge_per_sell: Decimal


@dataclass(frozen=True)
class FeeScheduleVersion:
    version_id: str
    effective_from: date
    description: str
    default_brokerage_cap: Decimal
    intraday_brokerage_pct: Decimal
    delivery_brokerage_flat: Decimal
    gst_rate: Decimal
    sebi_fee_rate: Decimal
    segments: Dict[str, SegmentFeeRule]


# Versioned, effective-date-based Indian NSE indicative statutory rules.
# Clearly labeled as ESTIMATED_RULE unless replaced by ACTUAL_IMPORTED contract note charges.
FEE_SCHEDULE_VERSIONS: list[FeeScheduleVersion] = [
    FeeScheduleVersion(
        version_id="NSE_IN_2024_10_01",
        effective_from=date(2024, 10, 1),
        description="NSE India post-Oct-2024 indicative F&O STT & true-to-label exchange slab",
        default_brokerage_cap=Decimal("20.00"),
        intraday_brokerage_pct=Decimal("0.0003"),
        delivery_brokerage_flat=Decimal("0.00"),
        gst_rate=Decimal("0.18"),
        sebi_fee_rate=Decimal("0.000001"),
        segments={
            "FNO_OPT": SegmentFeeRule(
                segment="FNO_OPT",
                stt_buy_rate=Decimal("0"),
                stt_sell_rate=Decimal("0.001"),
                exchange_txn_rate=Decimal("0.0003503"),
                stamp_buy_rate=Decimal("0.00003"),
                dp_charge_per_sell=Decimal("0"),
            ),
            "FNO_FUT": SegmentFeeRule(
                segment="FNO_FUT",
                stt_buy_rate=Decimal("0"),
                stt_sell_rate=Decimal("0.0002"),
                exchange_txn_rate=Decimal("0.0000173"),
                stamp_buy_rate=Decimal("0.00002"),
                dp_charge_per_sell=Decimal("0"),
            ),
            "EQ_INTRADAY": SegmentFeeRule(
                segment="EQ_INTRADAY",
                stt_buy_rate=Decimal("0"),
                stt_sell_rate=Decimal("0.00025"),
                exchange_txn_rate=Decimal("0.0000297"),
                stamp_buy_rate=Decimal("0.00003"),
                dp_charge_per_sell=Decimal("0"),
            ),
            "EQ_DELIVERY": SegmentFeeRule(
                segment="EQ_DELIVERY",
                stt_buy_rate=Decimal("0.001"),
                stt_sell_rate=Decimal("0.001"),
                exchange_txn_rate=Decimal("0.0000297"),
                stamp_buy_rate=Decimal("0.00015"),
                dp_charge_per_sell=Decimal("15.93"),
            ),
        },
    ),
    FeeScheduleVersion(
        version_id="NSE_IN_2023_04_01",
        effective_from=date(2023, 4, 1),
        description="NSE India historical pre-Oct-2024 indicative statutory schedule",
        default_brokerage_cap=Decimal("20.00"),
        intraday_brokerage_pct=Decimal("0.0003"),
        delivery_brokerage_flat=Decimal("0.00"),
        gst_rate=Decimal("0.18"),
        sebi_fee_rate=Decimal("0.000001"),
        segments={
            "FNO_OPT": SegmentFeeRule(
                segment="FNO_OPT",
                stt_buy_rate=Decimal("0"),
                stt_sell_rate=Decimal("0.000625"),
                exchange_txn_rate=Decimal("0.000495"),
                stamp_buy_rate=Decimal("0.00003"),
                dp_charge_per_sell=Decimal("0"),
            ),
            "FNO_FUT": SegmentFeeRule(
                segment="FNO_FUT",
                stt_buy_rate=Decimal("0"),
                stt_sell_rate=Decimal("0.000125"),
                exchange_txn_rate=Decimal("0.0000188"),
                stamp_buy_rate=Decimal("0.00002"),
                dp_charge_per_sell=Decimal("0"),
            ),
            "EQ_INTRADAY": SegmentFeeRule(
                segment="EQ_INTRADAY",
                stt_buy_rate=Decimal("0"),
                stt_sell_rate=Decimal("0.00025"),
                exchange_txn_rate=Decimal("0.0000322"),
                stamp_buy_rate=Decimal("0.00003"),
                dp_charge_per_sell=Decimal("0"),
            ),
            "EQ_DELIVERY": SegmentFeeRule(
                segment="EQ_DELIVERY",
                stt_buy_rate=Decimal("0.001"),
                stt_sell_rate=Decimal("0.001"),
                exchange_txn_rate=Decimal("0.0000322"),
                stamp_buy_rate=Decimal("0.00015"),
                dp_charge_per_sell=Decimal("15.93"),
            ),
        },
    ),
]


def resolve_fee_schedule(trade_date: date) -> FeeScheduleVersion:
    """Select the latest effective fee schedule whose effective_from <= trade_date."""
    sorted_versions = sorted(FEE_SCHEDULE_VERSIONS, key=lambda v: v.effective_from, reverse=True)
    for version in sorted_versions:
        if trade_date >= version.effective_from:
            return version
    return sorted_versions[-1]
