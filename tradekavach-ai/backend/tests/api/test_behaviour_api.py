def _register_user(client, email: str) -> dict[str, str]:
    resp = client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "full_name": "Mirror Tester",
            "password": "StrongPassword123!",
            "preferred_language": "en",
            "accept_non_advisory_terms": True,
        },
    )
    assert resp.status_code == 201
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


def test_behaviour_endpoints_require_auth(client):
    for path in (
        "/api/v1/behaviour/overview",
        "/api/v1/behaviour/overtrading",
        "/api/v1/behaviour/revenge-patterns",
        "/api/v1/behaviour/position-sizing",
        "/api/v1/behaviour/win-loss",
        "/api/v1/behaviour/time-analysis",
        "/api/v1/behaviour/discipline-score",
        "/api/v1/journal",
    ):
        r = client.get(path)
        assert r.status_code == 401


def test_behaviour_analytics_and_journal_crud_with_isolation(client):
    headers_a = _register_user(client, "mirror_a@example.com")
    headers_b = _register_user(client, "mirror_b@example.com")

    # Synthetic 6-trade CSV for User A
    csv_payload = (
        b"symbol,segment,trade_type,quantity,price,order_execution_time,broker\n"
        b"NIFTY26DEC24500CE,FNO_OPT,BUY,75,100.00,2026-12-18 09:20:00,groww\n"
        b"NIFTY26DEC24500CE,FNO_OPT,SELL,75,115.00,2026-12-18 09:35:00,groww\n"
        b"NIFTY26DEC24500PE,FNO_OPT,BUY,75,100.00,2026-12-18 09:55:00,groww\n"
        b"NIFTY26DEC24500PE,FNO_OPT,SELL,75,80.00,2026-12-18 10:10:00,groww\n"
        b"NIFTY26DEC24500PE,FNO_OPT,BUY,150,90.00,2026-12-18 10:14:00,groww\n"
        b"NIFTY26DEC24500PE,FNO_OPT,SELL,150,75.00,2026-12-18 10:25:00,groww\n"
        b"BANKNIFTY26DEC52000CE,FNO_OPT,BUY,30,200.00,2026-12-18 11:30:00,angelone\n"
        b"BANKNIFTY26DEC52000CE,FNO_OPT,SELL,30,225.00,2026-12-18 11:50:00,angelone\n"
        b"BANKNIFTY26DEC52100PE,FNO_OPT,BUY,30,180.00,2026-12-18 13:50:00,angelone\n"
        b"BANKNIFTY26DEC52100PE,FNO_OPT,SELL,30,195.00,2026-12-18 14:10:00,angelone\n"
        b"NIFTY26DEC24600CE,FNO_OPT,BUY,75,70.00,2026-12-18 14:30:00,groww\n"
        b"NIFTY26DEC24600CE,FNO_OPT,SELL,75,78.00,2026-12-18 14:50:00,groww\n"
    )
    up = client.post(
        "/api/v1/uploads/tradebook",
        headers=headers_a,
        files={"file": ("synthetic.csv", csv_payload, "text/csv")},
        data={"broker_name": "groww"},
    )
    assert up.status_code == 201
    assert up.json()["closed_trades_matched"] == 6

    # Invalid date range check
    bad_dates = client.get(
        "/api/v1/behaviour/overview?date_from=2026-12-20&date_to=2026-12-10",
        headers=headers_a,
    )
    assert bad_dates.status_code == 400

    # Overview for User A
    ov = client.get("/api/v1/behaviour/overview?is_demo=false&save_snapshot=true", headers=headers_a)
    assert ov.status_code == 200
    body = ov.json()
    assert body["total_trades_analyzed"] == 6
    assert body["revenge_patterns"]["flagged_events_count"] >= 1
    assert body["discipline_score"]["score"] is not None

    # User B sees 0 trades (strict isolation)
    ov_b = client.get("/api/v1/behaviour/overview?is_demo=false", headers=headers_b)
    assert ov_b.status_code == 200
    assert ov_b.json()["total_trades_analyzed"] == 0
    assert ov_b.json()["discipline_score"]["score"] is None

    # Journal CRUD for User A
    j_create = client.post(
        "/api/v1/journal",
        headers=headers_a,
        json={
            "trade_date": "2026-12-18",
            "setup_name": "ORB Breakout",
            "entry_reason": "5m VWAP reclaim",
            "exit_reason": "Target hit",
            "observations": "Followed stop loss",
            "notes": "Clean morning execution.",
            "rule_followed": True,
            "tags": ["breakout", "morning"],
        },
    )
    assert j_create.status_code == 201
    jid = j_create.json()["id"]
    assert "breakout" in j_create.json()["tags"]

    # Pagination & tag filtering
    j_list = client.get("/api/v1/journal?tag=breakout&limit=10&offset=0", headers=headers_a)
    assert j_list.status_code == 200
    assert j_list.json()["total"] == 1

    # User B cannot edit or delete User A's journal
    j_b_put = client.put(f"/api/v1/journal/{jid}", headers=headers_b, json={"notes": "Hijack"})
    assert j_b_put.status_code == 404
    j_b_del = client.delete(f"/api/v1/journal/{jid}", headers=headers_b)
    assert j_b_del.status_code == 404

    # User A updates & deletes journal
    j_put = client.put(
        f"/api/v1/journal/{jid}",
        headers=headers_a,
        json={"notes": "Updated observation.", "tags": ["reviewed"]},
    )
    assert j_put.status_code == 200
    assert j_put.json()["tags"] == ["reviewed"]

    j_del = client.delete(f"/api/v1/journal/{jid}", headers=headers_a)
    assert j_del.status_code == 200
