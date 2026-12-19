"""Phase 4 Independent Verification Suite: TradingMirror AI & OptionLens AI.

OptionLens reference values verified against Hull textbook European BSM case:
S=100, K=100, T=1.0 year (365 days), r=5%, q=0%, sigma=20%.
"""

from __future__ import annotations

import math

import pytest

from app.services.behaviour.scoring import compute_discipline_score
from app.services.options.greeks import calculate_greeks
from app.services.options.implied_volatility import solve_implied_volatility
from app.services.options.options_validation import OptionsValidationError, validate_option_inputs


def _reg(client, email: str) -> dict:
    r = client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "full_name": "Phase 4 Tester",
            "password": "StrongPass@123",
            "accept_non_advisory_terms": True,
        },
    )
    assert r.status_code == 201, r.text
    login = client.post("/api/v1/auth/login", json={"email": email, "password": "StrongPass@123"})
    assert login.status_code == 200, login.text
    return {"Authorization": f"Bearer {login.json()['access_token']}"}


# ── PART A: TRADINGMIRROR AI ─────────────────────────────────────────────────


def test_tradingmirror_empty_small_and_large_datasets():
    empty_ov = {"spike_days": [], "max_trades_in_day": 0}
    empty_rev = {"episodes": [], "episode_count": 0}
    empty_sz = {"cv": 0.0, "spike_count": 0}
    empty_wl = {"win_rate": 0.0, "max_consecutive_losses": 0}

    # Empty dataset -> no fabricated score
    empty_score = compute_discipline_score(
        total_trades=0,
        overtrading=empty_ov,
        revenge=empty_rev,
        sizing=empty_sz,
        win_loss=empty_wl,
        journal_count=0,
        max_daily_loss_rule=5000.0,
        max_consec_losses_rule=3,
        daily_series=[],
    )
    assert empty_score["score"] is None
    assert empty_score["confidence"] == "INSUFFICIENT"

    # Small dataset (< 5 trades) -> insufficient evidence
    small_score = compute_discipline_score(
        total_trades=3,
        overtrading=empty_ov,
        revenge=empty_rev,
        sizing=empty_sz,
        win_loss=empty_wl,
        journal_count=1,
        max_daily_loss_rule=5000.0,
        max_consec_losses_rule=3,
        daily_series=[],
    )
    assert small_score["score"] is None
    assert small_score["confidence"] == "INSUFFICIENT"

    # Large dataset (150 trades) -> valid bounded score 0..100
    large_score = compute_discipline_score(
        total_trades=150,
        overtrading={"spike_days": [], "max_trades_in_day": 6},
        revenge={"episodes": [], "episode_count": 0},
        sizing={"cv": 0.15, "spike_count": 0},
        win_loss={"win_rate": 0.55, "max_consecutive_losses": 2},
        journal_count=40,
        max_daily_loss_rule=5000.0,
        max_consec_losses_rule=3,
        daily_series=[{"date": "2025-03-01", "net_pnl": 500.0}],
    )
    assert large_score["score"] is not None
    assert 0 <= large_score["score"] <= 100
    assert large_score["confidence"] in ("LOW", "MEDIUM", "HIGH")


# ── PART B: OPTIONLENS AI (HULL TEXTBOOK REFERENCE ORACLE) ───────────────────


def test_optionlens_hull_bsm_reference_call_and_put():
    call_inp = validate_option_inputs(
        spot=100.0, strike=100.0, days_to_expiry=365.0,
        volatility=0.20, risk_free_rate=0.05, option_type="CALL", dividend_yield=0.0,
    )
    put_inp = validate_option_inputs(
        spot=100.0, strike=100.0, days_to_expiry=365.0,
        volatility=0.20, risk_free_rate=0.05, option_type="PUT", dividend_yield=0.0,
    )

    c = calculate_greeks(call_inp)
    p = calculate_greeks(put_inp)

    # Exact Hull textbook values
    assert abs(c["theoretical_price"] - 10.4506) < 0.005
    assert abs(p["theoretical_price"] - 5.5735) < 0.005

    # Put-Call parity: C - P = S - K * exp(-rT)
    lhs = c["theoretical_price"] - p["theoretical_price"]
    rhs = 100.0 - 100.0 * math.exp(-0.05 * 1.0)
    assert abs(lhs - rhs) < 0.005

    # Greeks oracles
    assert abs(c["greeks"]["delta"] - 0.636831) < 0.001
    assert abs(p["greeks"]["delta"] - (-0.363169)) < 0.001
    assert abs((c["greeks"]["delta"] - p["greeks"]["delta"]) - 1.0) < 0.0001
    assert abs(c["greeks"]["gamma"] - 0.018762) < 0.0005
    assert abs(c["greeks"]["gamma"] - p["greeks"]["gamma"]) < 0.0001
    assert abs(c["greeks"]["vega_per_1pct"] - 0.3752) < 0.005
    assert abs(c["greeks"]["theta_annual"] - (-6.4140)) < 0.02
    assert c["data_label"] == "THEORETICAL_BLACK_SCHOLES"

    # Implied volatility solver round-trip recovers sigma=0.20
    iv_res = solve_implied_volatility(
        market_price=c["theoretical_price"],
        spot=100.0, strike=100.0, days_to_expiry=365.0,
        risk_free_rate=0.05, option_type="CALL",
    )
    assert iv_res["converged"] is True
    assert abs(iv_res["implied_volatility"] - 0.20) < 0.002


def test_optionlens_expiry_and_invalid_inputs():
    # At expiry ITM Call
    itm_call = validate_option_inputs(
        spot=110.0, strike=100.0, days_to_expiry=0.0, volatility=0.20, risk_free_rate=0.05, option_type="CALL",
    )
    res_itm = calculate_greeks(itm_call)
    assert res_itm["theoretical_price"] == 10.0
    assert res_itm["greeks"]["delta"] == 1.0
    assert res_itm["greeks"]["gamma"] == 0.0
    assert res_itm["at_expiry_edge_case"] is True

    # Invalid volatility, negative strike, negative spot must raise OptionsValidationError
    with pytest.raises((OptionsValidationError, ValueError)):
        validate_option_inputs(spot=100.0, strike=100.0, days_to_expiry=30.0, volatility=0.0, risk_free_rate=0.05, option_type="CALL")
    with pytest.raises((OptionsValidationError, ValueError)):
        validate_option_inputs(spot=100.0, strike=-50.0, days_to_expiry=30.0, volatility=0.2, risk_free_rate=0.05, option_type="CALL")
    with pytest.raises((OptionsValidationError, ValueError)):
        validate_option_inputs(spot=-100.0, strike=100.0, days_to_expiry=30.0, volatility=0.2, risk_free_rate=0.05, option_type="PUT")


# ── PART C: USER ISOLATION & PERSISTENCE ─────────────────────────────────────


def test_phase4_journal_and_optionlens_user_isolation(client):
    ha = _reg(client, "p4_a@example.com")
    hb = _reg(client, "p4_b@example.com")

    # User A saves a journal entry
    j = client.post(
        "/api/v1/journal",
        headers=ha,
        json={"notes": "Followed breakout plan", "setup_name": "ORB", "rule_followed": True, "tags": ["disciplined"]},
    )
    assert j.status_code in (200, 201), j.text
    assert client.get("/api/v1/journal", headers=ha).json()["total"] >= 1
    assert client.get("/api/v1/journal", headers=hb).json()["total"] == 0

    # User A computes OptionLens Greeks and saves to history; User B sees 0
    g = client.post(
        "/api/v1/options/greeks",
        headers=ha,
        json={
            "spot": 24000.0, "strike": 24000.0, "days_to_expiry": 30.0,
            "volatility": 0.15, "risk_free_rate": 0.065, "option_type": "CALL",
        },
    )
    assert g.status_code == 200, g.text
    save = client.post(
        "/api/v1/options/history",
        headers=ha,
        json={
            "category": "GREEKS",
            "title": "NIFTY 24000 CE",
            "inputs": {"spot": 24000.0, "strike": 24000.0},
            "outputs": g.json()["greeks"],
        },
    )
    assert save.status_code in (200, 201), save.text
    ha_hist = client.get("/api/v1/options/history", headers=ha).json()
    hb_hist = client.get("/api/v1/options/history", headers=hb).json()
    assert len(ha_hist) >= 1
    assert len(hb_hist) == 0
