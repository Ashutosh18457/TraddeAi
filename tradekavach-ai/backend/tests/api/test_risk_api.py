def _register_and_auth(client, email: str) -> dict[str, str]:
    resp = client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "full_name": "Risk Tester",
            "password": "StrongPassword123!",
            "preferred_language": "en",
            "accept_non_advisory_terms": True,
        },
    )
    assert resp.status_code == 201
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


def test_risk_endpoints_require_auth(client):
    for path in (
        "/api/v1/risk/overview",
        "/api/v1/risk/rules",
        "/api/v1/risk/alerts",
        "/api/v1/risk/cooldown",
    ):
        assert client.get(path).status_code == 401


def test_risk_rules_alerts_dedupe_cooldown_and_isolation(client):
    headers_a = _register_and_auth(client, "risk_a@example.com")
    headers_b = _register_and_auth(client, "risk_b@example.com")

    # Create strict rule for User A
    rule_resp = client.post(
        "/api/v1/risk/rules",
        headers=headers_a,
        json={
            "rule_name": "Strict Expiry Guard",
            "is_enabled": True,
            "max_daily_loss": 1000,
            "max_trades_per_day": 2,
            "max_trades_per_hour": 2,
            "max_consecutive_losses": 2,
            "cooldown_minutes": 30,
            "max_position_value": 12000,
        },
    )
    assert rule_resp.status_code == 201
    rule_id = rule_resp.json()["id"]

    # Disable auto-created default rule so Strict Expiry Guard is primary
    rules_list = client.get("/api/v1/risk/rules", headers=headers_a).json()
    for r in rules_list:
        if r["id"] != rule_id:
            client.put(f"/api/v1/risk/rules/{r['id']}", headers=headers_a, json={"is_enabled": False})

    # Upload losing & oversized trades for User A
    csv_payload = (
        b"symbol,segment,trade_type,quantity,price,order_execution_time,broker\n"
        b"NIFTY26DEC24500CE,FNO_OPT,BUY,75,100.00,2026-12-18 09:20:00,groww\n"
        b"NIFTY26DEC24500CE,FNO_OPT,SELL,75,85.00,2026-12-18 09:30:00,groww\n"
        b"NIFTY26DEC24500PE,FNO_OPT,BUY,150,100.00,2026-12-18 09:35:00,groww\n"
        b"NIFTY26DEC24500PE,FNO_OPT,SELL,150,88.00,2026-12-18 09:45:00,groww\n"
        b"NIFTY26DEC24600CE,FNO_OPT,BUY,75,100.00,2026-12-18 09:50:00,groww\n"
        b"NIFTY26DEC24600CE,FNO_OPT,SELL,75,95.00,2026-12-18 10:00:00,groww\n"
    )
    up = client.post(
        "/api/v1/uploads/tradebook",
        headers=headers_a,
        files={"file": ("breach.csv", csv_payload, "text/csv")},
        data={"broker_name": "groww"},
    )
    assert up.status_code == 201

    # Call overview twice -> alerts generated once (duplicate prevention!)
    ov1 = client.get("/api/v1/risk/overview?is_demo=false", headers=headers_a)
    assert ov1.status_code == 200
    assert ov1.json()["overall_status"] == "BREACHED"
    first_created = ov1.json()["new_alerts_created"]
    assert first_created >= 2

    ov2 = client.get("/api/v1/risk/overview?is_demo=false", headers=headers_a)
    assert ov2.status_code == 200
    assert ov2.json()["new_alerts_created"] == 0

    alerts_a = client.get("/api/v1/risk/alerts?is_demo=false", headers=headers_a).json()
    assert len(alerts_a) == first_created
    alert_id = alerts_a[0]["id"]

    # User B isolation checks
    assert client.get("/api/v1/risk/alerts?is_demo=false", headers=headers_b).json() == []
    assert client.post(f"/api/v1/risk/alerts/{alert_id}/acknowledge", headers=headers_b).status_code == 404
    assert client.put(f"/api/v1/risk/rules/{rule_id}", headers=headers_b, json={"max_daily_loss": 9999}).status_code == 404

    # User A acknowledges alert
    ack = client.post(f"/api/v1/risk/alerts/{alert_id}/acknowledge", headers=headers_a)
    assert ack.status_code == 200
    assert ack.json()["resolution_status"] == "ACKNOWLEDGED"

    # Cooldown start -> status -> end
    cd_start = client.post(
        "/api/v1/risk/cooldown/start",
        headers=headers_a,
        json={"reason": "Reached loss streak", "duration_minutes": 30, "acknowledged": True},
    )
    assert cd_start.status_code == 201
    cd_stat = client.get("/api/v1/risk/cooldown", headers=headers_a).json()
    assert cd_stat["is_active"] is True
    assert cd_stat["remaining_seconds"] > 0

    cd_end = client.post("/api/v1/risk/cooldown/end", headers=headers_a)
    assert cd_end.status_code == 200
    assert client.get("/api/v1/risk/cooldown", headers=headers_a).json()["is_active"] is False

    # Delete rule
    assert client.delete(f"/api/v1/risk/rules/{rule_id}", headers=headers_a).status_code == 200
