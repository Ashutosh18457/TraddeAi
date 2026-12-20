"""Tests for unified one-click POST /api/v1/analyse endpoint (INDIA & GLOBAL)."""

from __future__ import annotations


def _reg_and_headers(client, email: str) -> dict[str, str]:
    resp = client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "full_name": "Unified Tester",
            "password": "StrongPassword123!",
            "preferred_language": "en",
            "accept_non_advisory_terms": True,
        },
    )
    assert resp.status_code == 201
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


def test_analyse_requires_auth_and_valid_market(client):
    assert client.post("/api/v1/analyse", json={"market": "INDIA"}).status_code == 401
    headers = _reg_and_headers(client, "analyse_auth@example.com")
    bad = client.post("/api/v1/analyse", headers=headers, json={"market": "MARS"})
    assert bad.status_code == 422


def test_analyse_india_and_global_markets(client):
    headers = _reg_and_headers(client, "analyse_markets@example.com")

    india = client.post("/api/v1/analyse", headers=headers, json={"market": "INDIA"})
    assert india.status_code == 200, india.text
    in_body = india.json()
    assert in_body["market"] == "INDIA"
    assert in_body["mode"] == "RESEARCH_ONLY"
    assert in_body["live_execution"] is False
    assert in_body["market_meta"]["exchange"] == "NSE"
    assert in_body["market_meta"]["timezone"] == "IST"
    assert in_body["market_meta"]["currency"] == "INR"
    assert in_body["market_meta"]["benchmark_symbol"] == "NIFTY50"
    assert in_body["sync"]["total_region_bars"] > 0
    assert len(in_body["insights"]) >= 2

    gl = client.post("/api/v1/analyse", headers=headers, json={"market": "GLOBAL"})
    assert gl.status_code == 200, gl.text
    gl_body = gl.json()
    assert gl_body["market"] == "GLOBAL"
    assert gl_body["mode"] == "RESEARCH_ONLY"
    assert gl_body["live_execution"] is False
    assert gl_body["market_meta"]["exchange"] == "FOREX"
    assert gl_body["market_meta"]["timezone"] == "UTC"
    assert gl_body["market_meta"]["currency"] == "USD"
    assert gl_body["market_meta"]["benchmark_symbol"] == "EURUSD"
    assert gl_body["sync"]["total_region_bars"] > 0
    assert len(gl_body["insights"]) >= 2


def test_health_and_cors_preflight(client):
    h1 = client.get("/health")
    h2 = client.get("/api/v1/health")
    assert h1.status_code == 200
    assert h2.status_code == 200
    assert h2.json()["status"] == "ok"
    assert h2.json()["redis"] in ("connected", "memory_fallback")

    for origin in ("http://localhost:3000", "http://127.0.0.1:3000"):
        preflight = client.options(
            "/api/v1/analyse",
            headers={
                "Origin": origin,
                "Access-Control-Request-Method": "POST",
                "Access-Control-Request-Headers": "authorization,content-type",
            },
        )
        assert preflight.status_code == 200
        assert preflight.headers.get("access-control-allow-origin") == origin
