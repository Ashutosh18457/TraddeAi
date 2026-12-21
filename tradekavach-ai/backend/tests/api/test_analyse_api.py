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
    assert "rf_probability_up" in in_body["ml_outlook"]
    assert "xgb_probability_up" in in_body["ml_outlook"]
    assert in_body["ml_outlook"]["price_forecast"]["lookback_window"] == 12
    assert "market_structure" in in_body
    assert "breadth_regime" in in_body["market_structure"]
    assert len(in_body["stock_predictions"]) >= 2
    assert len(in_body["up_stocks"]) + len(in_body["down_stocks"]) == len(in_body["stock_predictions"])
    assert len(in_body["agent_traces"]) == 7
    assert in_body["decision"]["recommendation"] in ("BUY_PAPER", "SELL_PAPER", "NO_TRADE")
    assert "brier_score" in in_body["performance_intelligence"]
    assert len(in_body["chart_series"]) >= 10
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


def test_live_1s_market_ticks_endpoint(client):
    assert client.get("/api/v1/analyse/live?market=INDIA").status_code == 401
    headers = _reg_and_headers(client, "analyse_live@example.com")

    live_in = client.get("/api/v1/analyse/live?market=INDIA", headers=headers)
    assert live_in.status_code == 200, live_in.text
    body = live_in.json()
    assert body["market"] == "INDIA"
    assert body["mode"] == "RESEARCH_ONLY"
    assert len(body["stock_predictions"]) >= 2
    assert len(body["up_stocks"]) + len(body["down_stocks"]) == len(body["stock_predictions"])
