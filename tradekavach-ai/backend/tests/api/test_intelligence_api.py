"""Tests for Personal Trader Mode (/api/v1/intelligence) powered by AMIE TradeKavachEngine."""

from __future__ import annotations


def test_list_instruments_analysis_only(client):
    r = client.get("/api/v1/intelligence/instruments")
    assert r.status_code == 200
    body = r.json()
    assert body["mode"] == "analysis_only"
    assert body["live_orders_enabled"] is False
    syms = {i["symbol"] for i in body["instruments"]}
    assert {"NIFTY50", "EURUSD"}.issubset(syms)


def test_analyse_nifty50_and_eurusd_honest_outputs(client):
    for sym in ("NIFTY50", "EURUSD"):
        r = client.post("/api/v1/intelligence/analyse", json={"symbol": sym})
        assert r.status_code == 200, r.text
        d = r.json()
        assert d["symbol"] == sym
        assert d["mode"] == "analysis_only"
        assert d["live_orders_enabled"] is False
        assert d["market_outlook"] in ("BULLISH", "BEARISH", "NEUTRAL")
        assert d["risk_level"] in ("LOW", "MEDIUM", "HIGH")
        assert d["bullish_probability"] is None  # never fabricate uncalibrated probability
        assert d["bearish_probability"] is None
        assert d["model_validation_status"] == "RESEARCH_ONLY"
        assert d["data_source_type"] == "SYNTHETIC"
        assert len(d["supporting_factors"]) >= 1
        assert len(d["risk_factors"]) >= 1
        assert "data_timestamp" in d


def test_analyse_invalid_instrument_rejected(client):
    r = client.post("/api/v1/intelligence/analyse", json={"symbol": "FAKECOIN"})
    assert r.status_code == 404
    assert "not supported" in r.json()["detail"].lower()
