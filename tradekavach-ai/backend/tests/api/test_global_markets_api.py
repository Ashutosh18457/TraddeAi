"""API integration tests for /api/v1/global (Exchanges, Search, Report, Scanner, Discovery)."""

from __future__ import annotations


def _reg(client, email: str) -> dict[str, str]:
    r = client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "full_name": "Global Tester",
            "password": "StrongPassword123!",
            "accept_non_advisory_terms": True,
        },
    )
    assert r.status_code == 201
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def test_global_exchanges_search_scanner_and_discovery(client):
    assert client.get("/api/v1/global/exchanges").status_code == 401
    headers = _reg(client, "global_tester@example.com")

    ex = client.get("/api/v1/global/exchanges", headers=headers)
    assert ex.status_code == 200
    assert ex.json()["count"] >= 16

    srch = client.get("/api/v1/global/search?q=NVIDIA&horizon=1w", headers=headers)
    assert srch.status_code == 200
    assert srch.json()["count"] >= 1
    nvda = srch.json()["results"][0]
    assert nvda["symbol"] == "NVDA"
    assert nvda["exchange"] == "NASDAQ"

    rep = client.get(f"/api/v1/global/securities/{nvda['security_id']}/report?horizon=1d", headers=headers)
    assert rep.status_code == 200
    assert rep.json()["mode"] == "RESEARCH_ONLY"
    assert "trading_plan" in rep.json()

    scan = client.get("/api/v1/global/scanner?filter=ALL&horizon=1d&limit=5", headers=headers)
    assert scan.status_code == 200
    assert scan.json()["count"] == 5

    ev = client.post(
        "/api/v1/global/discovery/event",
        headers=headers,
        json={
            "event_id": "api-ev-001",
            "event_type": "NEW_LISTING",
            "ticker": "QUANTX",
            "exchange": "NYSE",
            "company_name": "QuantX Corp",
            "source_provider": "nyse_feed",
        },
    )
    assert ev.status_code == 201
    assert ev.json()["action"] == "REGISTERED_NEW_LISTING"

    # Verify automatic research scheduler & new-listings audit log triggered
    listings = client.get("/api/v1/global/listings/new", headers=headers)
    assert listings.status_code == 200
    assert any(e["security_id"] == "SEC:NYSE:QUANTX" for e in listings.json()["events"])

    sched = client.get("/api/v1/global/scheduler/status", headers=headers)
    assert sched.status_code == 200
    assert sched.json()["completed_count"] >= 1

    # Verify registered newly discovered security is immediately searchable & has prediction report
    qx_rep = client.get("/api/v1/global/securities/SEC:NYSE:QUANTX/report?horizon=1d", headers=headers)
    assert qx_rep.status_code == 200
    assert qx_rep.json()["symbol"] == "QUANTX"
    assert "trading_plan" in qx_rep.json()
