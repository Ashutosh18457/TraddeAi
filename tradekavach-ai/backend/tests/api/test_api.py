from tests.helpers import seed_trades_from_csv


def _register_and_headers(client, email: str):
    resp = client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "full_name": "Test Trader",
            "password": "StrongPassword123!",
            "preferred_language": "en",
            "accept_non_advisory_terms": True,
        },
    )
    assert resp.status_code == 201
    token = resp.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def test_full_phase1_flow_and_user_isolation(client, db_session):
    headers_a = _register_and_headers(client, "trader_a@example.com")
    headers_b = _register_and_headers(client, "trader_b@example.com")

    # Manual upload routes must be removed
    assert client.post("/api/v1/uploads/tradebook", headers=headers_a).status_code == 404
    assert client.post("/api/v1/uploads/reconcile", headers=headers_a).status_code == 404

    # Seed real trades for User A
    csv_payload = (
        b"symbol,segment,trade_type,quantity,price,order_execution_time,broker\n"
        b"RELIANCE,EQ_INTRADAY,BUY,50,1250.00,2026-12-18 09:30:00,angelone\n"
        b"RELIANCE,EQ_INTRADAY,SELL,50,1270.00,2026-12-18 10:15:00,angelone\n"
    )
    matched = seed_trades_from_csv(db_session, "trader_a@example.com", csv_payload, broker_name="angelone")
    assert matched == 1

    # Load demo dataset for User A and verify real vs demo never mix
    demo_resp = client.post("/api/v1/analytics/demo-dataset", headers=headers_a)
    assert demo_resp.status_code == 201
    assert demo_resp.json()["is_demo_data"] is True

    real_dash = client.get("/api/v1/analytics/dashboard?is_demo=false", headers=headers_a)
    demo_dash = client.get("/api/v1/analytics/dashboard?is_demo=true", headers=headers_a)
    assert real_dash.json()["total_trades"] == 1
    assert real_dash.json()["gross_pnl"] == 1000.0
    assert demo_dash.json()["total_trades"] == 7

    # User B must see 0 trades (strict cross-account isolation)
    b_dash = client.get("/api/v1/analytics/dashboard?is_demo=false", headers=headers_b)
    assert b_dash.json()["total_trades"] == 0

    # Download PDF report for User A real data
    pdf_resp = client.get("/api/v1/reports/trueprofit/pdf?is_demo=false", headers=headers_a)
    assert pdf_resp.status_code == 200
    assert pdf_resp.headers["content-type"] == "application/pdf"
    assert pdf_resp.content.startswith(b"%PDF")

    # User-controlled data deletion
    del_resp = client.delete("/api/v1/privacy/trading-data", headers=headers_a)
    assert del_resp.status_code == 200
    after_del = client.get("/api/v1/analytics/dashboard?is_demo=false", headers=headers_a)
    assert after_del.json()["total_trades"] == 0

    # Logout revokes token
    logout_resp = client.post("/api/v1/auth/logout", headers=headers_a)
    assert logout_resp.status_code == 200
    me_after = client.get("/api/v1/auth/me", headers=headers_a)
    assert me_after.status_code == 401
