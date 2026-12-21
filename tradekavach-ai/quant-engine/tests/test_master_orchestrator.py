"""End-to-end tests for GARCH(1,1), HMM, Strategy Discovery, and 7-Agent MasterOrchestrator."""

from __future__ import annotations

from amie.config import EngineConfig
from amie.data import generate_synthetic_ohlc
from amie.orchestrator import MasterOrchestrator
from amie.strategy_discovery import discover_and_validate_strategies
from amie.volatility import fit_garch11_volatility, fit_hmm_regime_model


def test_garch11_and_hmm_regime_models():
    bars = generate_synthetic_ohlc("NIFTY50", bars=200, seed=42)
    garch = fit_garch11_volatility(bars)
    assert garch["model"] == "GARCH(1,1)"
    assert 0.0 < garch["persistence"] < 1.0
    assert garch["vol_regime"] in ("LOW_VOL", "NORMAL_VOL", "HIGH_VOL")

    hmm = fit_hmm_regime_model(bars)
    assert hmm["current_regime"] in ("BULL_QUIET", "SIDEWAYS_MIXED", "BEAR_VOLATILE")
    assert abs(sum(hmm["state_probabilities"].values()) - 1.0) < 0.05


def test_autonomous_strategy_discovery_rejects_unreliable():
    bars = generate_synthetic_ohlc("EURUSD", bars=240, seed=7)
    res = discover_and_validate_strategies(bars, "EURUSD", EngineConfig())
    assert res["accepted_count"] + res["rejected_count"] == 6
    for rej in res["rejected_strategies"]:
        assert rej["accepted"] is False
        assert len(rej["rejection_reasons"]) >= 1


def test_7_agent_master_orchestrator_end_to_end():
    bars = generate_synthetic_ohlc("NIFTY50", bars=260, seed=42)
    out = MasterOrchestrator().run("NIFTY50", market_region="INDIA", bars=bars, horizon="1d")

    traces = out["agent_traces"]
    assert len(traces) == 7
    assert [t["agent"] for t in traces] == [
        "DataIntelligenceAgent",
        "ResearchAgent",
        "QuantitativeResearchAgent",
        "PredictionAgent",
        "SentimentAgent",
        "RiskManagementAgent",
        "DecisionIntelligenceAgent",
    ]
    assert all(t["status"] in ("OK", "DEGRADED") for t in traces)

    dec = out["decision"]
    assert dec["mode"] == "RESEARCH_ONLY"
    assert dec["live_execution"] is False
    assert dec["instrument"] == "NIFTY50"
    assert dec["recommendation"] in ("BUY_PAPER", "SELL_PAPER", "NO_TRADE")
    assert 0.0 < dec["probability_up"] < 1.0
    assert dec["entry_zone"]["low"] <= dec["entry_zone"]["high"]
    assert len(dec["supporting_evidence"]) >= 3
