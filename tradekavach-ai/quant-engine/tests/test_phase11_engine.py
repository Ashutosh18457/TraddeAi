"""Phase 11 Automated Tests — data, causality, leakage, calibration, regimes, backtest v2, paper & monitoring."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from amie.aggregator import aggregate_predictions
from amie.backtest_v2 import run_backtest_v2
from amie.calibration import ProbabilityCalibrator, build_reliability_diagram, compute_brier_score, evaluate_calibration
from amie.config import EngineConfig
from amie.data import generate_synthetic_ohlc
from amie.features import ADVANCED_FEATURES, compute_advanced_features
from amie.market_data import (
    CorporateAction,
    DataProvenanceError,
    apply_corporate_action_adjustments,
    assert_no_synthetic_mix,
    detect_missing_candles,
    ingest_market_data,
)
from amie.monitoring import compute_psi, monitor_model_health
from amie.paper_trading import PaperTradingEngine
from amie.regime import detect_regimes, evaluate_regime_performance
from amie.training import assess_production_readiness, run_training_pipeline


def test_no_synthetic_real_mixing():
    assert_no_synthetic_mix("REAL_MARKET", "REAL_MARKET")
    with pytest.raises(DataProvenanceError):
        assert_no_synthetic_mix("REAL_MARKET", "SYNTHETIC")


def test_market_data_versioning_and_missing_candle_detection():
    bars = generate_synthetic_ohlc("NIFTY50", bars=60, seed=42)
    # Drop 2 weekday rows (indices 12, 13 = Mon/Tue) to simulate missing candles
    dropped = bars.drop(index=[12, 13]).reset_index(drop=True)
    _, meta = ingest_market_data(
        dropped,
        symbol="NIFTY50",
        timeframe="1d",
        source_name="fixture",
        source_type="SYNTHETIC",
    )
    assert meta.symbol == "NIFTY50"
    assert meta.timezone_normalized == "UTC"
    assert meta.duplicate_count == 0
    assert meta.version.startswith("NIFTY50_1d_synthetic_")
    missing = detect_missing_candles(dropped, "1d")
    assert missing["missing_count"] >= 1


def test_corporate_action_adjustment():
    bars = generate_synthetic_ohlc("NIFTY50", bars=40, seed=7)
    cutoff = str(bars["timestamp"].iloc[20])
    adj = apply_corporate_action_adjustments(
        bars,
        [CorporateAction(effective_date=cutoff, action_type="SPLIT", factor=0.5)],
    )
    assert np.isclose(adj["close"].iloc[0], bars["close"].iloc[0] * 0.5)
    assert np.isclose(adj["close"].iloc[25], bars["close"].iloc[25])


def test_advanced_features_are_strictly_causal():
    bars = generate_synthetic_ohlc("NIFTY50", bars=120, seed=42)
    feat_full = compute_advanced_features(bars)
    for col in ADVANCED_FEATURES:
        assert col in feat_full.columns

    # Mutate future bars after index 80 and verify features at index <= 80 are unchanged
    perturbed = bars.copy()
    for col in ("open", "high", "low", "close"):
        perturbed.loc[81:, col] = perturbed.loc[81:, col] * 1.5
    feat_pert = compute_advanced_features(perturbed)

    pd.testing.assert_frame_equal(
        feat_full.iloc[25:81].fillna(0.0),
        feat_pert.iloc[25:81].fillna(0.0),
        atol=1e-10,
    )


def test_platt_and_isotonic_calibration():
    rng = np.random.default_rng(42)
    raw = rng.uniform(0.2, 0.8, size=120)
    y = (rng.uniform(0.0, 1.0, size=120) < raw).astype(int)

    for method in ("platt", "isotonic"):
        cal = ProbabilityCalibrator(method=method).fit(raw[:60], y[:60])
        preds = cal.transform(raw[60:])
        assert np.all((preds >= 0.0) & (preds <= 1.0))
        ev = evaluate_calibration(y[60:], raw[60:], preds, method=method)
        assert ev["is_calibrated"] is True
        assert 0.0 <= ev["calibrated"]["brier_score"] <= 1.0
        assert len(ev["calibrated"]["reliability_diagram"]["bins"]) == 10

    assert 0.0 <= compute_brier_score(y, raw) <= 1.0
    assert 0.0 <= build_reliability_diagram(y, raw)["ece"] <= 1.0


def test_regime_detection_and_training_reproducibility():
    bars = generate_synthetic_ohlc("NIFTY50", bars=320, seed=42)
    reg = detect_regimes(bars)
    assert set(reg["trend_regime"].unique()).issubset({"TRENDING", "SIDEWAYS"})
    assert "composite_regime" in reg.columns

    cfg = EngineConfig(min_train=100, test_size=50, purge_gap=2, seed=42)
    r1 = run_training_pipeline(bars, "NIFTY50", "random_forest", cfg, source_type="SYNTHETIC", embargo=2)
    r2 = run_training_pipeline(bars, "NIFTY50", "random_forest", cfg, source_type="SYNTHETIC", embargo=2)

    assert r1["model_version"] == r2["model_version"]
    assert r1["overall_accuracy"] == r2["overall_accuracy"]
    assert r1["all_leakage_checks_passed"] is True
    # Synthetic model MUST never be marked PRODUCTION_READY
    assert r1["readiness"]["is_production_ready"] is False
    assert r1["readiness"]["readiness_status"] == "RESEARCH_ONLY"

    reg_eval = evaluate_regime_performance(
        r1["predictions_frame"]["target"].to_numpy(),
        r1["predictions_frame"]["raw_probability_up"].to_numpy(),
        r1["predictions_frame"]["composite_regime"],
    )
    assert set(reg_eval.keys()) == {"TRENDING", "SIDEWAYS", "HIGH_VOLATILITY", "LOW_VOLATILITY"}


def test_prediction_aggregator_guards():
    # Risk halt forces NO_TRADE
    halted = aggregate_predictions(rf_prob_up=0.9, xgb_prob_up=0.9, risk_halted=True)
    assert halted["signal"] == "NO_TRADE"

    # Strong disagreement forces NO_TRADE
    disagree = aggregate_predictions(rf_prob_up=0.8, xgb_prob_up=0.3)
    assert disagree["signal"] == "NO_TRADE"

    # Conflicting trend downgrades to NEUTRAL
    conflict = aggregate_predictions(rf_prob_up=0.7, xgb_prob_up=0.72, trend_direction="DOWN", is_calibrated=True)
    assert conflict["signal"] == "NEUTRAL"

    # Aligned calibrated signals emit BULLISH
    bull = aggregate_predictions(rf_prob_up=0.7, xgb_prob_up=0.72, trend_direction="UP", is_calibrated=True)
    assert bull["signal"] == "BULLISH"
    assert bull["confidence_level"] == "CALIBRATED"


def test_backtest_v2_no_overlap_and_costs():
    bars = generate_synthetic_ohlc("EURUSD", bars=300, seed=42)
    cfg = EngineConfig(min_train=100, test_size=50, purge_gap=2, confidence=0.52, seed=42)
    trained = run_training_pipeline(bars, "EURUSD", "xgboost", cfg, source_type="SYNTHETIC")
    bt = run_backtest_v2(bars, trained["predictions_frame"], "EURUSD", cfg, allow_overlap=False)
    assert bt["engine"] == "backtest_v2"
    trades = bt["trades"]
    for i in range(1, len(trades)):
        assert trades[i]["entry_index"] > trades[i - 1]["exit_index"]
    if trades:
        assert bt["metrics"]["total_costs"] > 0.0
        assert all(t["exit_reason"] in {"STOP_LOSS", "TAKE_PROFIT", "TIME_EXIT"} for t in trades)


def test_paper_trading_and_monitoring():
    pt = PaperTradingEngine(initial_equity=100_000.0, cost_rate_per_side=0.0005)
    p1 = pt.open_position(symbol="NIFTY50", side="BUY", quantity=10.0, entry_price=24000.0)
    summary_open = pt.summary(mark_prices={"NIFTY50": 24100.0})
    assert summary_open["open_positions"] == 1
    assert summary_open["unrealized_pnl"] > 0.0

    pt.close_position(p1.trade_id, exit_price=24200.0)
    summary_closed = pt.summary()
    assert summary_closed["closed_trades"] == 1
    assert summary_closed["realized_pnl"] > 0.0
    assert summary_closed["live_execution"] is False

    rng = np.random.default_rng(1)
    ref_p = rng.uniform(0.3, 0.7, size=100)
    cur_p = rng.uniform(0.6, 0.95, size=100)
    assert compute_psi(ref_p, cur_p) > 0.25
    health = monitor_model_health(
        ref_probabilities=ref_p,
        cur_probabilities=cur_p,
        ref_accuracy=0.58,
        cur_accuracy=0.45,
        ref_brier=0.22,
        cur_brier=0.30,
    )
    assert health["status"] == "CRITICAL"
    assert health["alert_count"] >= 3


def test_readiness_gate_strict():
    res = assess_production_readiness(
        source_type="SYNTHETIC",
        oos_rows=500,
        overall_accuracy=0.65,
        calibrated_brier=0.20,
        calibrated_ece=0.03,
        all_leakage_passed=True,
    )
    assert res["is_production_ready"] is False
    assert any("SYNTHETIC" in b for b in res["blockers"])
