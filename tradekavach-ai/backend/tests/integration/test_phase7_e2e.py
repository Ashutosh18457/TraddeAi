"""Phase 7 Complete End-to-End System Integration Test Suite.

Exercises the entire TradeKavach AI workflow:
Register -> Login -> Upload -> Parse -> DB -> TrueProfit -> RiskKavach ->
TradingMirror -> OptionLens -> AMIE Quant/ML -> TradeReport -> Cross-User Isolation.
"""

from __future__ import annotations

import io
from datetime import datetime, timedelta

from amie.data import generate_synthetic_ohlc


def _reg_and_login(client, email: str, password: str = "StrongPass@123") -> dict:
    r = client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "full_name": "E2E Trader",
            "password": password,
            "accept_non_advisory_terms": True,
        },
    )
    assert r.status_code == 201, r.text
    login = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert login.status_code == 200, login.text
    return {"Authorization": f"Bearer {login.json()['access_token']}"}


def test_e2e_new_user_empty_state(client):
    h = _reg_and_login(client, "e2e_empty@example.com")
    dash = client.get("/api/v1/analytics/dashboard", headers=h)
    assert dash.status_code == 200
    assert dash.json()["total_trades"] == 0
    assert dash.json()["net_pnl"] == 0.0

    tm = client.get("/api/v1/behaviour/overview", headers=h)
    assert tm.status_code == 200
    assert tm.json()["discipline_score"]["score"] is None
    assert tm.json()["discipline_score"]["confidence"] == "INSUFFICIENT"

    rk = client.get("/api/v1/risk/overview", headers=h)
    assert rk.status_code == 200


def test_e2e_full_12_step_journey_and_isolation(client):
    ha = _reg_and_login(client, "e2e_user_a@example.com")
    hb = _reg_and_login(client, "e2e_user_b@example.com")

    # Invalid file rejected
    bad = client.post(
        "/api/v1/uploads/tradebook",
        headers=ha,
        data={"broker_name": "zerodha"},
        files={"file": ("malware.exe", io.BytesIO(b"MZ\x90\x00"), "application/octet-stream")},
    )
    assert bad.status_code in (400, 415, 422)

    # Valid tradebook CSV with 6 closed trades (mix of wins & losses)
    rows = ["symbol,side,quantity,price,executed_at,segment,exchange"]
    t0 = datetime(2025, 3, 5, 9, 20)
    prices = [(100, 110), (100, 92), (100, 108), (100, 95), (100, 90), (100, 115)]
    for i, (bp, sp) in enumerate(prices):
        sym = f"NIFTY25MAR24{i}00CE"
        rows.append(f"{sym},BUY,50,{bp},{(t0 + timedelta(minutes=i*20)).strftime('%Y-%m-%d %H:%M:%S')},FNO_OPT,NSE")
        rows.append(f"{sym},SELL,50,{sp},{(t0 + timedelta(minutes=i*20+10)).strftime('%Y-%m-%d %H:%M:%S')},FNO_OPT,NSE")
    csv_bytes = "\n".join(rows).encode("utf-8")

    # Upload
    up = client.post(
        "/api/v1/uploads/tradebook",
        headers=ha,
        data={"broker_name": "zerodha"},
        files={"file": ("e2e_trades.csv", io.BytesIO(csv_bytes), "text/csv")},
    )
    assert up.status_code in (200, 201), up.text

    # Duplicate upload handled gracefully (no crash; rejected or flagged duplicate)
    up_dup = client.post(
        "/api/v1/uploads/tradebook",
        headers=ha,
        data={"broker_name": "zerodha"},
        files={"file": ("e2e_trades.csv", io.BytesIO(csv_bytes), "text/csv")},
    )
    assert up_dup.status_code in (200, 201, 409)

    # TrueProfit Analytics
    # Gross = (10-8+8-5-10+15)*50 = 10*50 = +500.0
    dash = client.get("/api/v1/analytics/dashboard", headers=ha).json()
    assert dash["total_trades"] == 6
    assert dash["gross_pnl"] == 500.0
    assert dash["net_pnl"] < dash["gross_pnl"]

    # RiskKavach Analysis
    rk = client.get("/api/v1/risk/overview?target_date=2025-03-05", headers=ha)
    assert rk.status_code == 200

    # TradingMirror Insights (>= 5 trades => discipline score computed!)
    tm = client.get("/api/v1/behaviour/overview", headers=ha)
    assert tm.status_code == 200
    assert tm.json()["discipline_score"]["score"] is not None
    assert 0 <= tm.json()["discipline_score"]["score"] <= 100

    # OptionLens Analysis
    opt = client.post(
        "/api/v1/options/greeks",
        headers=ha,
        json={"spot": 24000, "strike": 24000, "days_to_expiry": 30, "volatility": 0.15, "risk_free_rate": 0.065, "option_type": "CALL"},
    )
    assert opt.status_code == 200
    assert opt.json()["data_label"] == "THEORETICAL_BLACK_SCHOLES"

    # AMIE Quant & ML Evaluation
    qh = client.get("/api/v1/quant/health")
    assert qh.status_code == 200
    assert qh.json()["live_trading_enabled"] is False

    pred = client.post(
        "/api/v1/ml/predict",
        headers=ha,
        json={"symbol": "NIFTY50", "timeframe": "1d", "rf_prob_up": 0.65, "xgb_prob_up": 0.63, "market_regime": "TRENDING", "trend_direction": "UP", "is_calibrated": True},
    )
    assert pred.status_code == 200
    assert pred.json()["signal"] == "BULLISH"

    # TradeReport Generation & PDF Export
    rep = client.post(
        "/api/v1/reports/custom",
        headers=ha,
        json={"period_start": "2025-03-01", "period_end": "2025-03-10"},
    )
    assert rep.status_code in (200, 201), rep.text
    rid = rep.json()["id"]
    pdf = client.get(f"/api/v1/reports/{rid}/download?format=pdf", headers=ha)
    assert pdf.status_code == 200 and pdf.content[:4] == b"%PDF"

    # Cross-User Isolation: User B sees ZERO of User A's data
    assert client.get("/api/v1/analytics/dashboard", headers=hb).json()["total_trades"] == 0
    assert client.get(f"/api/v1/reports/{rid}", headers=hb).status_code == 404
    assert client.get("/api/v1/ml/paper-trades", headers=hb).json()["count"] == 0
