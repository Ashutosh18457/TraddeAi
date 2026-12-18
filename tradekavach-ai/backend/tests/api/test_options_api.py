def _register(client, email: str) -> dict[str, str]:
    resp = client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "full_name": "Options Tester",
            "password": "StrongPassword123!",
            "preferred_language": "en",
            "accept_non_advisory_terms": True,
        },
    )
    assert resp.status_code == 201
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


def test_options_endpoints_require_auth(client):
    assert client.get("/api/v1/options/health").status_code == 401
    assert client.get("/api/v1/options/strategies").status_code == 401
    assert client.get("/api/v1/options/history").status_code == 401
    assert client.post("/api/v1/options/greeks", json={}).status_code == 401


def test_options_full_api_flow_and_user_isolation(client):
    headers_a = _register(client, "opt_a@example.com")
    headers_b = _register(client, "opt_b@example.com")

    health = client.get("/api/v1/options/health", headers=headers_a)
    assert health.status_code == 200
    assert health.json()["manual_mode_ready"] is True

    # Greeks calculation
    g_resp = client.post(
        "/api/v1/options/greeks",
        headers=headers_a,
        json={
            "underlying_symbol": "NIFTY",
            "spot": 24500,
            "strike": 24500,
            "option_type": "CALL",
            "volatility": 0.18,
            "risk_free_rate": 0.07,
            "days_to_expiry": 14,
        },
    )
    assert g_resp.status_code == 200
    assert g_resp.json()["data_label"] == "THEORETICAL_BLACK_SCHOLES"
    call_px = g_resp.json()["theoretical_price"]

    # Theta decay
    th_resp = client.post(
        "/api/v1/options/theta-decay",
        headers=headers_a,
        json={
            "underlying_symbol": "NIFTY",
            "spot": 24500,
            "strike": 24500,
            "option_type": "CALL",
            "days_to_expiry": 14,
            "volatility": 0.18,
        },
    )
    assert th_resp.status_code == 200
    assert len(th_resp.json()["decay_curve"]) >= 4

    # Implied Volatility solver round-trip + save snapshot
    iv_resp = client.post(
        "/api/v1/options/implied-volatility",
        headers=headers_a,
        json={
            "underlying_symbol": "NIFTY",
            "market_price": call_px,
            "spot": 24500,
            "strike": 24500,
            "option_type": "CALL",
            "days_to_expiry": 14,
            "risk_free_rate": 0.07,
            "save_snapshot": True,
        },
    )
    assert iv_resp.status_code == 200
    assert abs(iv_resp.json()["implied_volatility_pct"] - 18.0) < 0.2
    assert iv_resp.json()["historical_iv_metrics"]["available"] is False

    # Arbitrage violation returns 400
    bad_iv = client.post(
        "/api/v1/options/implied-volatility",
        headers=headers_a,
        json={
            "underlying_symbol": "NIFTY",
            "market_price": 10.0,
            "spot": 24500,
            "strike": 24000,
            "option_type": "CALL",
            "days_to_expiry": 14,
        },
    )
    assert bad_iv.status_code == 400

    # Payoff & Strategy Builder & Scenario
    pay = client.post(
        "/api/v1/options/payoff",
        headers=headers_a,
        json={
            "underlying_symbol": "NIFTY",
            "current_spot": 24500,
            "legs": [{"option_type": "CALL", "side": "BUY", "strike": 24500, "premium": 150, "quantity": 75}],
        },
    )
    assert pay.status_code == 200
    assert pay.json()["breakeven_points"] == [24650.0]

    strats = client.get("/api/v1/options/strategies", headers=headers_a)
    assert strats.status_code == 200
    assert len(strats.json()["strategies"]) == 7

    sim = client.post(
        "/api/v1/options/strategies/simulate",
        headers=headers_a,
        json={"underlying_symbol": "NIFTY", "strategy_code": "IRON_CONDOR", "spot": 24500, "step_width": 100, "quantity": 75},
    )
    assert sim.status_code == 200
    assert len(sim.json()["legs"]) == 4

    scen = client.post(
        "/api/v1/options/scenario",
        headers=headers_a,
        json={"underlying_symbol": "NIFTY", "spot": 24500, "strike": 24500, "option_type": "CALL", "days_to_expiry": 10, "volatility": 0.18},
    )
    assert scen.status_code == 200
    assert scen.json()["data_label"] == "HYPOTHETICAL_SIMULATION"

    # Save history & verify isolation
    hist_save = client.post(
        "/api/v1/options/history",
        headers=headers_a,
        json={"category": "GREEKS", "title": "NIFTY ATM Call Check", "inputs": {"spot": 24500}, "outputs": {"price": call_px}},
    )
    assert hist_save.status_code == 201

    assert len(client.get("/api/v1/options/history", headers=headers_a).json()) == 1
    assert len(client.get("/api/v1/options/history", headers=headers_b).json()) == 0
