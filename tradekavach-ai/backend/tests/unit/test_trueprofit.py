from datetime import date, datetime
from decimal import Decimal

from app.services.charge_rules import resolve_fee_schedule
from app.services.parsers import ParsedFill
from app.services.trueprofit import (
    compute_round_trip_charges,
    match_fills_fifo,
    reconcile_contract_note_totals,
)


def test_effective_date_rule_versioning():
    old_rule = resolve_fee_schedule(date(2024, 5, 10))
    new_rule = resolve_fee_schedule(date(2024, 10, 15))
    assert old_rule.version_id == "NSE_IN_2023_04_01"
    assert new_rule.version_id == "NSE_IN_2024_10_01"
    assert new_rule.segments["FNO_OPT"].stt_sell_rate > old_rule.segments["FNO_OPT"].stt_sell_rate


def test_estimated_vs_actual_imported_charges():
    _, gross_est, ch_est, net_est, src_est, ver_est, _ = compute_round_trip_charges(
        segment="FNO_OPT",
        trade_date=date(2026, 12, 18),
        quantity=Decimal("75"),
        buy_price=Decimal("100"),
        sell_price=Decimal("110"),
    )
    assert gross_est == Decimal("750.0000")
    assert src_est == "ESTIMATED_RULE"
    assert ver_est == "NSE_IN_2024_10_01"
    assert ch_est > Decimal("40")
    assert net_est == gross_est - ch_est

    _, gross_act, ch_act, net_act, src_act, _, _ = compute_round_trip_charges(
        segment="FNO_OPT",
        trade_date=date(2026, 12, 18),
        quantity=Decimal("75"),
        buy_price=Decimal("100"),
        sell_price=Decimal("110"),
        actual_brokerage=Decimal("40.00"),
        actual_statutory=Decimal("18.50"),
    )
    assert src_act == "ACTUAL_IMPORTED"
    assert ch_act == Decimal("58.5000")
    assert net_act == gross_act - Decimal("58.5000")


def test_fifo_matching_partial_fills_and_reconciliation():
    fills = [
        ParsedFill("NIFTY26DEC24500CE", "FNO_OPT", "NSE", "BUY", Decimal("150"), Decimal("100"), datetime(2026, 12, 18, 9, 20), "groww", None, None, None),
        ParsedFill("NIFTY26DEC24500CE", "FNO_OPT", "NSE", "SELL", Decimal("75"), Decimal("120"), datetime(2026, 12, 18, 9, 40), "groww", None, None, None),
        ParsedFill("NIFTY26DEC24500CE", "FNO_OPT", "NSE", "SELL", Decimal("75"), Decimal("130"), datetime(2026, 12, 18, 10, 5), "groww", None, None, None),
    ]
    trades, open_legs = match_fills_fifo(fills)
    assert len(trades) == 2
    assert open_legs == 0
    assert trades[0].gross_pnl == Decimal("1500.0000")
    assert trades[1].gross_pnl == Decimal("2250.0000")

    rec = reconcile_contract_note_totals(trades, stated_gross_pnl=Decimal("3750.00"))
    assert rec["computed_gross_pnl"] == 3750.0
    assert rec["gross_discrepancy"] == 0.0
