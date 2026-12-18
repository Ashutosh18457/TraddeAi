"""API integration tests for Phase 9 /api/v1/quant endpoints."""

from fastapi.testclient import TestClient

from app.main import app
from app.services.quant.engine_bridge import _ensure_quant_engine_on_path

_ensure_quant_engine_on_path()
from amie.data import generate_synthetic_ohlc  # noqa: E402

client = TestClient(app)


def _sample_bars(symbol: str, count: int = 200):
    df = generate_synthetic_ohlc(symbol, bars=count, seed=42)
    df["timestamp"] = df["timestamp"].dt.strftime("%Y-%m-%dT%H:%M:%SZ")
    return df.to_dict(orient="records")


def test_quant_health_paper_only():
    r = client.get("/api/v1/quant/health")
    assert r.status_code == 200
    body = r.json()
    assert body["mode"] == "paper"
    assert body["live_trading_enabled"] is False


def test_quant_validate_data_valid_and_invalid():
    bars = _sample_bars("EURUSD", 40)
    ok = client.post("/api/v1/quant/validate-data", json={"symbol": "EURUSD", "bars": bars})
    assert ok.status_code == 200
    assert ok.json()["status"] == "VALID"

    # Strip timezone from first bar -> must reject with 422
    bad_bars = list(bars)
    bad_bars[0] = {**bad_bars[0], "timestamp": "2025-01-01T00:00:00"}
    err = client.post("/api/v1/quant/validate-data", json={"symbol": "EURUSD", "bars": bad_bars})
    assert err.status_code == 422


def test_quant_position_size_and_drawdown_endpoints():
    ps = client.post(
        "/api/v1/quant/position-size",
        json={"symbol": "NIFTY50", "atr_fraction": 0.01, "risk_fraction": 0.005, "max_exposure": 1.0, "account_equity": 100000},
    )
    assert ps.status_code == 200
    assert ps.json()["exposure_fraction"] == 0.25

    dd = client.post(
        "/api/v1/quant/drawdown-check",
        json={"peak_equity": 100000, "current_equity": 89000, "max_drawdown": 0.10},
    )
    assert dd.status_code == 200
    assert dd.json()["halted"] is True
    assert dd.json()["requires_explicit_reset"] is True


def test_quant_evaluate_and_backtest_endpoints():
    bars = _sample_bars("NIFTY50", 200)
    settings = {"mode": "paper", "min_train": 80, "test_size": 40, "purge_gap": 2, "seed": 42}

    ev = client.post(
        "/api/v1/quant/evaluate",
        json={"symbol": "NIFTY50", "model": "random_forest", "bars": bars, "settings": settings},
    )
    assert ev.status_code == 200
    assert ev.json()["all_leakage_checks_passed"] is True

    bt = client.post(
        "/api/v1/quant/backtest",
        json={"symbol": "NIFTY50", "model": "random_forest", "bars": bars, "settings": settings},
    )
    assert bt.status_code == 200
    assert bt.json()["mode"] == "paper"
    assert "metrics" in bt.json()["backtest"]
