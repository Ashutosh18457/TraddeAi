"""Phase 3 Independent Functional, Calculation & Integration Tests: TrueProfit AI & RiskKavach AI.

All expected figures are independently computed test oracles using exact Decimal arithmetic
against the documented NSE_IN_2024_10_01 / NSE_IN_2023_04_01 statutory fee schedules.
"""

from __future__ import annotations

import io
from datetime import date, datetime, timedelta
from decimal import Decimal, ROUND_HALF_UP

import pytest

from app.services.behaviour import TradeRecord
from app.services.parsers import ParsedFill
from app.services.risk.atr_sizing import evaluate_atr_position_sizing
from app.services.risk.drawdown_breaker import evaluate_drawdown_circuit_breaker
from app.services.trueprofit import (
    compute_round_trip_charges,
    match_fills_fifo,
    reconcile_contract_note_totals,
)


def _q4(v: Decimal) -> Decimal:
    return v.quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)


def _reg_user(client, email: str = "phase3@example.com", password: str = "StrongPass@123") -> dict:
    r = client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "full_name": "Phase 3 Auditor",
            "password": password,
            "accept_non_advisory_terms": True,
        },
    )
    assert r.status_code == 201, r.text
    login = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert login.status_code == 200, login.text
    return {"Authorization": f"Bearer {login.json()['access_token']}"}


# ── PART A: TRUEPROFIT AI (INDEPENDENT ORACLES) ──────────────────────────────


def test_trueprofit_fno_opt_exact_oracle():
    """Oracle: BUY 100 NIFTY OPT @ 100, SELL 100 @ 120 on 2024-11-15 (NSE_IN_2024_10_01)."""
    qty = Decimal("100")
    buy_p = Decimal("100")
    sell_p = Decimal("120")
    buy_val = Decimal("10000")
    sell_val = Decimal("12000")
    turnover = Decimal("22000")

    exp_gross = Decimal("2000.0000")
    exp_brok = Decimal("40.0000")  # ₹20 buy + ₹20 sell flat cap
    exp_stt = _q4(sell_val * Decimal("0.001"))  # 12.0000
    exp_exch = _q4(turnover * Decimal("0.0003503"))  # 7.7066
    exp_sebi = _q4(turnover * Decimal("0.000001"))  # 0.0220
    exp_stamp = _q4(buy_val * Decimal("0.00003"))  # 0.3000
    exp_gst = _q4((exp_brok + exp_exch + exp_sebi) * Decimal("0.18"))  # 8.5911
    exp_total = _q4(exp_brok + exp_stt + exp_exch + exp_sebi + exp_stamp + exp_gst)
    exp_net = _q4(exp_gross - exp_total)

    got_turn, got_gross, got_total, got_net, src, ver, items = compute_round_trip_charges(
        segment="FNO_OPT",
        trade_date=date(2024, 11, 15),
        quantity=qty,
        buy_price=buy_p,
        sell_price=sell_p,
    )
    by_type = {i.charge_type: i.amount for i in items}

    assert ver == "NSE_IN_2024_10_01"
    assert src == "ESTIMATED_RULE"
    assert got_turn == _q4(turnover)
    assert got_gross == exp_gross
    assert by_type["BROKERAGE"] == exp_brok
    assert by_type["STT"] == exp_stt
    assert by_type["EXCHANGE_TXN"] == exp_exch
    assert by_type["SEBI"] == exp_sebi
    assert by_type["STAMP_DUTY"] == exp_stamp
    assert by_type["GST"] == exp_gst
    assert got_total == exp_total
    assert got_net == exp_net


def test_trueprofit_all_asset_classes_and_losing_trade():
    """Verify EQ_INTRADAY, EQ_DELIVERY (with DP charge), and FNO_FUT losing trade."""
    # EQ_INTRADAY small value (percentage brokerage < ₹20 cap)
    _, gross_i, total_i, net_i, _, _, items_i = compute_round_trip_charges(
        segment="EQ_INTRADAY",
        trade_date=date(2025, 1, 10),
        quantity=Decimal("10"),
        buy_price=Decimal("500"),   # val 5000 -> brok 1.50
        sell_price=Decimal("490"),  # val 4900 -> brok 1.47
    )
    brok_i = {c.charge_type: c.amount for c in items_i}["BROKERAGE"]
    assert gross_i == Decimal("-100.0000")
    assert brok_i == Decimal("2.9700")
    assert net_i == gross_i - total_i

    # EQ_DELIVERY includes DP charge ₹15.93 and ₹0 brokerage
    _, _, _, _, _, _, items_d = compute_round_trip_charges(
        segment="EQ_DELIVERY",
        trade_date=date(2025, 1, 10),
        quantity=Decimal("5"),
        buy_price=Decimal("1000"),
        sell_price=Decimal("1100"),
    )
    d_map = {c.charge_type: c.amount for c in items_d}
    assert d_map["BROKERAGE"] == Decimal("0.0000")
    assert d_map["DP_CHARGE"] == Decimal("15.9300")

    # Pre-Oct-2024 schedule uses NSE_IN_2023_04_01
    _, _, _, _, _, ver_old, items_old = compute_round_trip_charges(
        segment="FNO_OPT",
        trade_date=date(2024, 6, 1),
        quantity=Decimal("100"),
        buy_price=Decimal("100"),
        sell_price=Decimal("120"),
    )
    assert ver_old == "NSE_IN_2023_04_01"
    assert {c.charge_type: c.amount for c in items_old}["STT"] == Decimal("7.5000")  # 12000 * 0.000625


def test_trueprofit_mixed_provenance_partial_exits_and_reconciliation():
    # MIXED provenance (actual brokerage + estimated statutory)
    _, _, total_m, _, src_m, _, _ = compute_round_trip_charges(
        segment="FNO_FUT",
        trade_date=date(2025, 2, 1),
        quantity=Decimal("50"),
        buy_price=Decimal("24000"),
        sell_price=Decimal("24100"),
        actual_brokerage=Decimal("35.00"),
        actual_statutory=None,
    )
    assert src_m == "MIXED"
    assert total_m > Decimal("35.00")

    # Multiple entries + partial exits (FIFO)
    t0 = datetime(2025, 2, 1, 9, 20)
    fills = [
        ParsedFill(broker_name="zerodha", exchange="NSE", segment="EQ_INTRADAY", symbol="INFY", side="BUY", quantity=Decimal("10"), price=Decimal("1500"), executed_at=t0, external_order_id=None, imported_brokerage=None, imported_statutory_charges=None),
        ParsedFill(broker_name="zerodha", exchange="NSE", segment="EQ_INTRADAY", symbol="INFY", side="BUY", quantity=Decimal("10"), price=Decimal("1510"), executed_at=t0 + timedelta(minutes=5), external_order_id=None, imported_brokerage=None, imported_statutory_charges=None),
        ParsedFill(broker_name="zerodha", exchange="NSE", segment="EQ_INTRADAY", symbol="INFY", side="SELL", quantity=Decimal("15"), price=Decimal("1520"), executed_at=t0 + timedelta(minutes=20), external_order_id=None, imported_brokerage=None, imported_statutory_charges=None),
    ]
    matched, open_legs = match_fills_fifo(fills)
    assert len(matched) == 2  # 10 @ 1500->1520 and 5 @ 1510->1520
    assert matched[0].gross_pnl == Decimal("200.0000")
    assert matched[1].gross_pnl == Decimal("50.0000")
    assert open_legs == 1  # remaining 5 shares still open

    rec_ok = reconcile_contract_note_totals(
        matched,
        stated_gross_pnl=Decimal("250.00"),
        stated_total_charges=sum((m.total_charges for m in matched), Decimal("0")),
    )
    assert rec_ok["reconciled"] is True

    rec_bad = reconcile_contract_note_totals(matched, stated_gross_pnl=Decimal("500.00"))
    assert rec_bad["reconciled"] is False
    assert rec_bad["gross_discrepancy"] == -250.0


# ── PART B: RISKKAVACH AI (BOUNDARY, INVALID & NON-BYPASSABILITY) ────────────


def test_riskkavach_atr_sizing_and_invalid_inputs():
    # Normal scaling: 0.005 / (2 * 0.02) = 0.125
    res = evaluate_atr_position_sizing(atr_fraction=0.02, risk_fraction=0.005, max_exposure=1.0, account_equity=Decimal("100000"))
    assert res["status"] == "SCALED"
    assert res["exposure_fraction"] == 0.125
    assert res["suggested_notional"] == 12500.0

    # Extreme low vol capped at max_exposure
    cap = evaluate_atr_position_sizing(atr_fraction=0.0005, risk_fraction=0.005, max_exposure=0.5)
    assert cap["status"] == "CAPPED"
    assert cap["exposure_fraction"] == 0.5

    # Invalid inputs rejected
    for bad_atr in (0.0, -0.01, float("nan"), float("inf")):
        with pytest.raises(ValueError):
            evaluate_atr_position_sizing(atr_fraction=bad_atr)


def test_riskkavach_drawdown_breaker_cannot_be_bypassed_by_recovery():
    now = datetime(2025, 3, 1, 10, 0)
    trades = [
        TradeRecord(id="t1", symbol="NIFTY", segment="FNO_OPT", broker_name="zerodha", quantity=Decimal("50"), turnover=Decimal("10000"), gross_pnl=Decimal("-12000"), total_charges=Decimal("50"), net_pnl=Decimal("-12050"), entry_time=now, exit_time=now + timedelta(minutes=10), trade_date=now.date(), holding_minutes=10),
        TradeRecord(id="t2", symbol="NIFTY", segment="FNO_OPT", broker_name="zerodha", quantity=Decimal("50"), turnover=Decimal("10000"), gross_pnl=Decimal("25000"), total_charges=Decimal("50"), net_pnl=Decimal("24950"), entry_time=now + timedelta(minutes=15), exit_time=now + timedelta(minutes=25), trade_date=now.date(), holding_minutes=10),
    ]
    res = evaluate_drawdown_circuit_breaker(trades=trades, initial_equity=Decimal("100000"), max_drawdown_pct=0.10)
    # Must STAY halted even though t2 recovered equity above initial 100,000!
    assert res["halted"] is True
    assert res["requires_explicit_reset"] is True
    assert res["status"] == "BREACHED"
    assert res["trades_preserved"] == 2
    assert len(res["alerts"]) == 1


# ── PART C: END-TO-END INTEGRATION (TRUEPROFIT → RISKKAVACH) ─────────────────


def test_trueprofit_to_riskkavach_integration(client):
    headers = _reg_user(client, "tp_rk_int@example.com")

    # Configure tight daily loss rule (₹500) and max_consecutive_losses=2
    rule = client.post(
        "/api/v1/risk/rules",
        headers=headers,
        json={
            "rule_name": "Strict Intraday Guard",
            "max_daily_loss": 500.0,
            "max_trades_per_day": 10,
            "max_trades_per_hour": 5,
            "max_consecutive_losses": 2,
            "cooldown_minutes": 15,
        },
    )
    assert rule.status_code in (200, 201), rule.text

    # Upload CSV tradebook with 2 consecutive losing trades totaling > ₹500 loss
    csv_data = (
        "symbol,side,quantity,price,executed_at,segment,exchange\n"
        "NIFTY25MAR24000CE,BUY,50,100,2025-03-01 09:20:00,FNO_OPT,NSE\n"
        "NIFTY25MAR24000CE,SELL,50,90,2025-03-01 09:30:00,FNO_OPT,NSE\n"
        "NIFTY25MAR24000PE,BUY,50,100,2025-03-01 09:40:00,FNO_OPT,NSE\n"
        "NIFTY25MAR24000PE,SELL,50,92,2025-03-01 09:50:00,FNO_OPT,NSE\n"
    )
    up = client.post(
        "/api/v1/uploads/tradebook",
        headers=headers,
        data={"broker_name": "zerodha"},
        files={"file": ("phase3_trades.csv", io.BytesIO(csv_data.encode("utf-8")), "text/csv")},
    )
    assert up.status_code in (200, 201), up.text

    # Verify TrueProfit dashboard matches: gross loss = -500 + -400 = -900
    dash = client.get("/api/v1/analytics/dashboard", headers=headers)
    assert dash.status_code == 200, dash.text
    d = dash.json()
    assert d["gross_pnl"] == -900.0
    assert d["net_pnl"] < -900.0  # charges make net worse than gross

    # Verify RiskKavach receives the EXACT TrueProfit trades & triggers BREACHED + persists alerts
    rk = client.get("/api/v1/risk/overview?target_date=2025-03-01", headers=headers)
    assert rk.status_code == 200, rk.text
    assert rk.json()["overall_status"] == "BREACHED"
    alerts = client.get("/api/v1/risk/alerts", headers=headers)
    assert alerts.status_code == 200, alerts.text
    assert len(alerts.json()) >= 1
