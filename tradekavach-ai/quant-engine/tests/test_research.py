"""Unit tests for AMIE research comparison, ablation, artifact persistence & prediction formatter."""

from __future__ import annotations

import numpy as np
import pytest

from amie.config import EngineConfig
from amie.data import generate_synthetic_ohlc
from amie.research import (
    _build_research_pipeline,
    compare_models,
    format_research_prediction,
    load_model_artifact,
    run_feature_ablation,
    save_model_artifact,
)


def test_compare_models_identical_splits_and_holdout():
    bars = generate_synthetic_ohlc("NIFTY50", bars=360, seed=42)
    cfg = EngineConfig(min_train=100, test_size=40, purge_gap=2, confidence=0.55, seed=42)
    res = compare_models(bars, "NIFTY50", cfg, source_type="SYNTHETIC", holdout_fraction=0.20, embargo=2)

    assert res["source_type"] == "SYNTHETIC"
    assert res["untouched_holdout_rows"] > 0
    assert len(res["models"]) >= 4  # LR, RF, XGB, Ensemble (+ LightGBM if installed)
    assert all(m["all_leakage_checks_passed"] for m in res["models"])
    assert res["selected_model"] in {m["model"] for m in res["models"]}


def test_feature_ablation_reports_all_groups():
    bars = generate_synthetic_ohlc("EURUSD", bars=300, seed=42)
    cfg = EngineConfig(min_train=100, test_size=50, purge_gap=2, seed=42)
    ab = run_feature_ablation(bars, cfg, model_name="random_forest")
    assert ab[0]["group_removed"] == "NONE (ALL_18_FEATURES)"
    assert len(ab) == 7  # baseline + 6 groups


def test_model_artifact_persistence_and_checksum(tmp_path):
    bars = generate_synthetic_ohlc("NIFTY50", bars=80, seed=42)
    X = bars[["open", "high", "low", "close"]].to_numpy(dtype=float)
    y = np.array([i % 2 for i in range(len(X))], dtype=int)
    pipe = _build_research_pipeline("logistic_regression", seed=42)
    pipe.fit(X, y)

    saved = save_model_artifact(pipe, tmp_path, {"model_version": "test_lr_v1"})
    loaded = load_model_artifact(saved["artifact_path"], expected_sha256=saved["sha256"])
    np.testing.assert_allclose(pipe.predict_proba(X[:5]), loaded.predict_proba(X[:5]))

    with pytest.raises(ValueError, match="checksum mismatch"):
        load_model_artifact(saved["artifact_path"], expected_sha256="deadbeef")


def test_format_research_prediction_abstains_safely():
    uncal = format_research_prediction(
        probability_up=0.75,
        market_regime="HIGH_VOLATILITY",
        expected_volatility=0.025,
        model_version="v1",
        data_timestamp="2026-12-19T00:00:00Z",
        is_calibrated=False,
    )
    assert uncal["prediction"] == "LOW_CONFIDENCE"
    assert uncal["risk_classification"] == "HIGH"

    bad = format_research_prediction(
        probability_up=float("nan"),
        market_regime="SIDEWAYS",
        expected_volatility=0.01,
        model_version="v1",
        data_timestamp="2026-12-19T00:00:00Z",
        is_calibrated=True,
    )
    assert bad["prediction"] == "NO_SIGNAL"

    bull = format_research_prediction(
        probability_up=0.68,
        market_regime="TRENDING",
        expected_volatility=0.008,
        model_version="v1",
        data_timestamp="2026-12-19T00:00:00Z",
        is_calibrated=True,
    )
    assert bull["prediction"] == "BULLISH"
    assert bull["risk_classification"] == "LOW"
