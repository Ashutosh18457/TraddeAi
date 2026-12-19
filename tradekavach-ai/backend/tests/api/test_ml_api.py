"""Phase 11 FastAPI integration tests — auth, user isolation, DB persistence & ML pipeline."""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "quant-engine" / "src"))

from amie.data import generate_synthetic_ohlc


def _register_and_login(client, email: str, password: str = "StrongPass@123") -> dict:
    r = client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "full_name": "Quant Tester",
            "password": password,
            "accept_non_advisory_terms": True,
        },
    )
    assert r.status_code in (200, 201), r.text
    login = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert login.status_code == 200, login.text
    token = login.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def test_ml_endpoints_require_auth(client):
    assert client.get("/api/v1/ml/health").status_code == 401
    assert client.get("/api/v1/ml/data/status").status_code == 401
    assert client.get("/api/v1/ml/models").status_code == 401
    assert client.get("/api/v1/ml/paper-trades").status_code == 401


def test_ml_full_flow_and_user_isolation(client):
    headers_a = _register_and_login(client, "phase11_a@example.com")
    headers_b = _register_and_login(client, "phase11_b@example.com")

    bars = generate_synthetic_ohlc("NIFTY50", bars=200, seed=42).to_dict(orient="records")
    for row in bars:
        row["timestamp"] = row["timestamp"].isoformat().replace("+00:00", "Z")

    # Health
    h = client.get("/api/v1/ml/health", headers=headers_a)
    assert h.status_code == 200
    assert h.json()["live_broker_execution"] is False

    # Ingest dataset
    ing = client.post(
        "/api/v1/ml/data/ingest",
        headers=headers_a,
        json={
            "symbol": "NIFTY50",
            "timeframe": "1d",
            "source_name": "test_fixture",
            "source_type": "SYNTHETIC",
            "bars": bars,
        },
    )
    assert ing.status_code == 200, ing.text
    assert ing.json()["status"] in ("INGESTED", "EXISTS")

    # Train & persist model version
    tr = client.post(
        "/api/v1/ml/train",
        headers=headers_a,
        json={
            "symbol": "NIFTY50",
            "timeframe": "1d",
            "model": "random_forest",
            "source_type": "SYNTHETIC",
            "feature_set": "basic",
            "calibration_method": "platt",
            "embargo": 2,
            "bars": bars,
        },
    )
    assert tr.status_code == 200, tr.text
    body = tr.json()
    assert body["all_leakage_checks_passed"] is True
    assert body["readiness"]["is_production_ready"] is False
    model_id = body["model_version_id"]

    # User A sees model; User B MUST NOT
    assert client.get(f"/api/v1/ml/models/{model_id}/performance", headers=headers_a).status_code == 200
    assert client.get(f"/api/v1/ml/models/{model_id}/performance", headers=headers_b).status_code == 404

    # Prediction persistence
    pred = client.post(
        "/api/v1/ml/predict",
        headers=headers_a,
        json={
            "symbol": "NIFTY50",
            "timeframe": "1d",
            "rf_prob_up": 0.68,
            "xgb_prob_up": 0.66,
            "market_regime": "TRENDING",
            "trend_direction": "UP",
            "is_calibrated": True,
        },
    )
    assert pred.status_code == 200, pred.text
    assert pred.json()["signal"] == "BULLISH"

    # Paper trade persistence + user isolation
    pt = client.post(
        "/api/v1/ml/paper-trades",
        headers=headers_a,
        json={
            "symbol": "NIFTY50",
            "side": "BUY",
            "quantity": 10.0,
            "entry_price": 24000.0,
            "prediction_id": pred.json()["prediction_id"],
        },
    )
    assert pt.status_code == 200, pt.text
    assert pt.json()["live_execution"] is False
    assert client.get("/api/v1/ml/paper-trades", headers=headers_a).json()["count"] >= 1
    assert client.get("/api/v1/ml/paper-trades", headers=headers_b).json()["count"] == 0


def test_ml_region_filtering_india_vs_global(client):
    headers = _register_and_login(client, "phase12_region@example.com")

    nifty_bars = generate_synthetic_ohlc("NIFTY50", bars=160, seed=11).to_dict(orient="records")
    eurusd_bars = generate_synthetic_ohlc("EURUSD", bars=160, seed=22).to_dict(orient="records")
    for rows in (nifty_bars, eurusd_bars):
        for r in rows:
            r["timestamp"] = r["timestamp"].isoformat().replace("+00:00", "Z")

    for sym, rows in (("NIFTY50", nifty_bars), ("EURUSD", eurusd_bars)):
        ing = client.post(
            "/api/v1/ml/data/ingest",
            headers=headers,
            json={"symbol": sym, "timeframe": "1d", "source_name": "auto_etl", "source_type": "SYNTHETIC", "bars": rows},
        )
        assert ing.status_code == 200, ing.text
        tr = client.post(
            "/api/v1/ml/train",
            headers=headers,
            json={"symbol": sym, "timeframe": "1d", "model": "random_forest", "source_type": "SYNTHETIC", "feature_set": "basic", "bars": rows},
        )
        assert tr.status_code == 200, tr.text

    india_status = client.get("/api/v1/ml/data/status?region=INDIA", headers=headers)
    assert india_status.status_code == 200
    assert india_status.json()["region_filter"] == "INDIA"
    assert all(d["market_region"] == "INDIA" for d in india_status.json()["datasets"])
    assert any(d["symbol"] == "NIFTY50" for d in india_status.json()["datasets"])

    global_models = client.get("/api/v1/ml/models?region=GLOBAL", headers=headers)
    assert global_models.status_code == 200
    assert global_models.json()["region_filter"] == "GLOBAL"
    assert all(m["market_region"] == "GLOBAL" for m in global_models.json()["models"])
    assert any(m["symbol"] == "EURUSD" for m in global_models.json()["models"])
