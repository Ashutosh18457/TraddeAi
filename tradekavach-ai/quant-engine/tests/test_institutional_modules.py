"""Automated test suite for all 10 institutional AMIE engine modules + Simplicity-First SDK."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from amie.data import generate_synthetic_ohlc
from amie.data_quality import assess_data_quality
from amie.deep_learning import DeepLearningUnavailableError, deep_learning_status, require_deep_learning_backend
from amie.execution import DuplicateOrderError, LiveExecutionBlockedError, PaperExecutionEngine
from amie.lifecycle import ModelCandidateMetrics, ModelRegistryLifecycle
from amie.observability import telemetry
from amie.portfolio import optimize_portfolio
from amie.quant_research import analyze_market_statistics, bootstrap_sharpe_ci, correlation_matrix
from amie.risk_metrics import compute_var_cvar, run_stress_tests
from amie.sdk import TradeKavachEngine
from amie.strategy import MeanReversionStrategy, MomentumStrategy, evaluate_strategy


def test_observability_telemetry_tracks_latency_and_errors():
    telemetry.reset()
    with telemetry.track("op.ok"):
        _ = sum(range(100))
    with pytest.raises(RuntimeError):
        with telemetry.track("op.err"):
            raise RuntimeError("boom")
    snap = telemetry.snapshot()
    assert snap["op.ok"]["count"] == 1
    assert snap["op.ok"]["errors"] == 0
    assert snap["op.err"]["errors"] == 1


def test_data_quality_detects_spikes_and_staleness():
    bars = generate_synthetic_ohlc("NIFTY50", bars=60, seed=42)
    q = assess_data_quality(bars, max_stale_hours=1.0)
    assert q["is_stale"] is True
    assert q["row_count"] == 60
    assert 0.0 <= q["quality_score"] <= 100.0


def test_quant_research_stats_corr_and_bootstrap():
    n = generate_synthetic_ohlc("NIFTY50", bars=100, seed=42)
    e = generate_synthetic_ohlc("EURUSD", bars=100, seed=42)
    st = analyze_market_statistics(n)
    assert st["trend"] in ("UPTREND", "DOWNTREND", "SIDEWAYS")
    assert st["market_behaviour"] in ("MEAN_REVERTING", "MOMENTUM", "RANDOM_WALK_LIKE")

    corr = correlation_matrix({"NIFTY50": n["close"], "EURUSD": e["close"]})
    assert np.isclose(corr["NIFTY50"]["NIFTY50"], 1.0)

    rets = n["close"].pct_change().dropna().to_numpy(dtype=float)
    ci = bootstrap_sharpe_ci(rets, n_bootstrap=200, seed=42)
    assert ci["ci_lower"] <= ci["sharpe_median"] <= ci["ci_upper"]


def test_risk_metrics_var_cvar_and_stress_tests():
    rng = np.random.default_rng(42)
    rets = rng.normal(0.0, 0.01, size=250)
    vc = compute_var_cvar(rets, confidence=0.95, portfolio_value=100_000.0)
    assert vc["cvar_fraction"] >= vc["var_fraction"] > 0.0
    assert vc["cvar_amount"] >= vc["var_amount"]

    stress = run_stress_tests(portfolio_value=100_000.0, weights={"NIFTY50": 0.6, "EURUSD": 0.4})
    assert len(stress["scenarios"]) == 4
    crash = next(s for s in stress["scenarios"] if s["scenario"] == "crash_-10pct")
    assert np.isclose(crash["estimated_pnl_impact"], -10_000.0)


def test_portfolio_optimization_all_methods():
    rng = np.random.default_rng(42)
    df = pd.DataFrame(
        {
            "A": rng.normal(0.0, 0.01, size=120),
            "B": rng.normal(0.0, 0.02, size=120),
            "C": rng.normal(0.0, 0.03, size=120),
        }
    )
    for method in ("inverse_volatility", "min_variance", "risk_parity"):
        res = optimize_portfolio(df, method=method)
        assert np.isclose(sum(res["weights"].values()), 1.0, atol=1e-4)
        assert all(w >= 0.0 for w in res["weights"].values())
        assert res["diversification_ratio"] >= 1.0 - 1e-4


def test_strategy_engine_next_bar_evaluation():
    bars = generate_synthetic_ohlc("NIFTY50", bars=120, seed=42)
    m_res = evaluate_strategy(bars, MomentumStrategy(10, 25), cost_bps_per_side=2.0)
    r_res = evaluate_strategy(bars, MeanReversionStrategy(20, 1.5), cost_bps_per_side=2.0)
    assert m_res["bars"] == 120
    assert r_res["bars"] == 120
    assert m_res["max_drawdown_pct"] >= 0.0


def test_execution_fsm_duplicate_prevention_kill_switch_and_live_lock():
    with pytest.raises(LiveExecutionBlockedError):
        PaperExecutionEngine(allow_live_execution=True)

    eng = PaperExecutionEngine()
    o1 = eng.submit_order(symbol="NIFTY50", side="BUY", quantity=10, price=24000.0, client_order_id="cid-1")
    assert o1.status == "FILLED"
    assert o1.mode == "paper"

    # Duplicate client_order_id strictly rejected
    with pytest.raises(DuplicateOrderError):
        eng.submit_order(symbol="NIFTY50", side="BUY", quantity=10, price=24000.0, client_order_id="cid-1")

    # Kill switch blocks all new orders
    eng.activate_kill_switch("Drawdown breached")
    o2 = eng.submit_order(symbol="NIFTY50", side="SELL", quantity=5, price=24000.0, client_order_id="cid-2")
    assert o2.status == "REJECTED"

    # Reset restores execution
    eng.reset_kill_switch(reviewed_by="risk-officer", reason="Verified recovery")
    o3 = eng.submit_order(symbol="NIFTY50", side="SELL", quantity=5, price=24000.0, client_order_id="cid-3")
    assert o3.status == "FILLED"


def test_lifecycle_governance_blocks_synthetic_and_supports_rollback():
    lc = ModelRegistryLifecycle()

    # Synthetic model MUST be blocked even with great metrics
    syn = ModelCandidateMetrics("m_syn", "SYNTHETIC", 500, 0.60, 0.20, 0.03, True)
    r_syn = lc.evaluate_promotion(syn, approved_by="quant-lead")
    assert r_syn["promoted"] is False

    # Valid REAL_MARKET champion approved
    v1 = ModelCandidateMetrics("m_real_v1", "REAL_MARKET", 500, 0.66, 0.23, 0.04, True)
    assert lc.evaluate_promotion(v1, approved_by="quant-lead")["promoted"] is True

    # Weak challenger blocked
    weak = ModelCandidateMetrics("m_weak", "REAL_MARKET", 500, 0.659, 0.23, 0.04, True)
    assert lc.evaluate_promotion(weak, approved_by="quant-lead")["promoted"] is False

    # Better challenger promoted & rollback restores v1
    v2 = ModelCandidateMetrics("m_real_v2", "REAL_MARKET", 600, 0.63, 0.21, 0.03, True)
    assert lc.evaluate_promotion(v2, approved_by="quant-lead")["promoted"] is True
    assert lc.champion.model_version == "m_real_v2"

    rb = lc.rollback(reason="Live drift detected")
    assert rb["to_version"] == "m_real_v1"
    assert lc.champion.model_version == "m_real_v1"


def test_deep_learning_protocol_honestly_gated():
    st = deep_learning_status()
    assert "LSTM" in st["registered_architectures"]
    if not st["available"]:
        with pytest.raises(DeepLearningUnavailableError):
            require_deep_learning_backend("LSTM")


def test_simplicity_first_sdk_single_call():
    bars = generate_synthetic_ohlc("NIFTY50", bars=120, seed=42)
    engine = TradeKavachEngine()
    out = engine.analyze(bars, symbol="NIFTY50", source_type="SYNTHETIC")
    assert out["symbol"] == "NIFTY50"
    assert out["mode"] == "paper"
    assert out["market_outlook"] in ("BULLISH", "BEARISH", "NEUTRAL")
    assert out["risk_level"] in ("LOW", "MEDIUM", "HIGH")
    assert "low" in out["expected_movement_range"] and "high" in out["expected_movement_range"]
    assert len(out["important_factors"]) >= 1
    assert out["direction_probability"] is None  # no uncalibrated fake probability!

    # Live mode rejected
    with pytest.raises(ValueError):
        TradeKavachEngine(mode="live")
