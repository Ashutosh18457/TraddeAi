"""Unit tests for multi-market categorization, ETL providers, and Champion/Challenger orchestrator."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import patch

import numpy as np
import pytest

from amie.data import (
    categorize_symbol,
    generate_synthetic_ohlc,
    get_provider_for_region,
    list_universe_symbols,
)
from amie.ingestion import run_region_ingestion
from amie.mlops import DriftThresholds, HoldoutMetrics, RetrainOrchestrator


def test_india_vs_global_categorization_and_timezone_isolation():
    india = categorize_symbol("NIFTY50")
    assert india.market_region == "INDIA"
    assert india.exchange == "NSE"
    assert india.timezone == "Asia/Kolkata"
    assert india.timezone_label == "IST"
    assert india.currency == "INR"

    global_fx = categorize_symbol("EURUSD")
    assert global_fx.market_region == "GLOBAL"
    assert global_fx.exchange == "FOREX"
    assert global_fx.timezone == "UTC"
    assert global_fx.currency == "USD"

    spx = categorize_symbol("SPX")
    assert spx.market_region == "GLOBAL"
    assert spx.exchange == "NYSE"
    assert spx.timezone == "America/New_York"
    assert spx.timezone_label == "EST"
    assert spx.currency == "USD"

    # Region provider refuses cross-region symbols
    india_provider = get_provider_for_region("INDIA")
    with pytest.raises(ValueError, match="Region isolation error"):
        india_provider.fetch_ohlcv("EURUSD")

    # Universe lists are strictly partitioned
    assert all(u.market_region == "INDIA" for u in list_universe_symbols("INDIA"))
    assert all(u.market_region == "GLOBAL" for u in list_universe_symbols("GLOBAL"))


def test_automated_region_ingestion_validates_and_tags_metadata():
    res = run_region_ingestion("INDIA", symbols=["NIFTY50"], lookback_bars=120)
    assert len(res.batches) == 1
    b = res.batches[0]
    assert b.symbol == "NIFTY50"
    assert b.market_region == "INDIA"
    assert b.exchange == "NSE"
    assert b.currency == "INR"
    assert len(b.bars) == 120


def test_drift_trigger_fires_only_when_threshold_exceeded(tmp_path: Path):
    bars = generate_synthetic_ohlc("NIFTY50", bars=260, seed=42)
    orch = RetrainOrchestrator(
        tmp_path / "registry",
        drift_thresholds=DriftThresholds(
            max_pred_psi=100.0,
            max_brier_degradation=0.50,
            max_accuracy_drop=0.50,
            max_brier_score=0.90,
        ),
    )

    # First cycle registers v1.0.0 Champion
    first = orch.run_cycle(bars, symbol="NIFTY50", market_region="INDIA", holdout_size=60, force_retrain=True)
    assert first.promoted is True
    assert first.version_tag == "v1.0.0"

    # With relaxed thresholds and force_retrain=False, drift does NOT fire
    no_drift = orch.run_cycle(bars, symbol="NIFTY50", market_region="INDIA", holdout_size=60, force_retrain=False)
    assert no_drift.action == "NO_RETRAIN_NEEDED"
    assert no_drift.drift_triggered is False

    # With strict thresholds (max_brier_score=0.05), drift DOES fire
    strict_orch = RetrainOrchestrator(
        tmp_path / "registry",
        drift_thresholds=DriftThresholds(max_brier_score=0.05),
    )
    champ = strict_orch.load_active_champion("INDIA", "NIFTY50")
    triggered, report = strict_orch.check_drift(champ, bars.iloc[-60:].reset_index(drop=True))
    assert triggered is True
    assert len(report["trigger_reasons"]) >= 1


def test_champion_wins_discards_challenger_and_keeps_champion(tmp_path: Path):
    bars = generate_synthetic_ohlc("EURUSD", bars=260, seed=7)
    orch = RetrainOrchestrator(tmp_path / "registry")

    init = orch.run_cycle(bars, symbol="EURUSD", market_region="GLOBAL", holdout_size=60, force_retrain=True)
    assert init.promoted is True
    champ_sha = init.artifact_sha256

    # Force Challenger to score worse on holdout -> Champion must win
    worse_metrics = HoldoutMetrics(accuracy=0.40, brier_score=0.35, log_loss=0.80, sharpe_ratio=-0.5, max_drawdown=0.02, holdout_rows=60)
    better_metrics = HoldoutMetrics(accuracy=0.62, brier_score=0.20, log_loss=0.58, sharpe_ratio=1.2, max_drawdown=0.02, holdout_rows=60)

    with patch("amie.mlops.retrain_orchestrator._compute_holdout_metrics", side_effect=[worse_metrics, better_metrics]):
        decision = orch.run_cycle(bars, symbol="EURUSD", market_region="GLOBAL", holdout_size=60, force_retrain=True)

    assert decision.promoted is False
    assert decision.action == "DISCARDED"
    assert decision.version_tag == "v1.0.0"
    assert decision.artifact_sha256 == champ_sha
    assert Path(decision.audit_report_path).exists()


def test_challenger_wins_promotes_new_sha256_and_supports_rollback(tmp_path: Path):
    bars = generate_synthetic_ohlc("NIFTY50", bars=260, seed=42)
    orch = RetrainOrchestrator(tmp_path / "registry")

    v1 = orch.run_cycle(bars, symbol="NIFTY50", market_region="INDIA", holdout_size=60, force_retrain=True)
    assert v1.promoted is True
    assert v1.version_tag == "v1.0.0"

    # Challenger outperforms Champion on holdout -> promoted to v1.1.0 with new SHA-256
    challenger_metrics = HoldoutMetrics(accuracy=0.68, brier_score=0.18, log_loss=0.52, sharpe_ratio=1.5, max_drawdown=0.03, holdout_rows=60)
    champion_metrics = HoldoutMetrics(accuracy=0.52, brier_score=0.25, log_loss=0.69, sharpe_ratio=0.3, max_drawdown=0.04, holdout_rows=60)

    with patch("amie.mlops.retrain_orchestrator._compute_holdout_metrics", side_effect=[challenger_metrics, champion_metrics]):
        v2 = orch.run_cycle(bars, symbol="NIFTY50", market_region="INDIA", holdout_size=60, force_retrain=True)

    assert v2.promoted is True
    assert v2.action == "PROMOTED"
    assert v2.version_tag == "v1.1.0"
    assert v2.artifact_sha256 != v1.artifact_sha256
    assert Path(v2.artifact_path).exists()

    # 1-click rollback restores v1.0.0
    rb = orch.rollback("INDIA", "NIFTY50", reason="Post-promotion live check")
    assert rb["from_version"] == "v1.1.0"
    assert rb["to_version"] == "v1.0.0"
    restored = orch.load_active_champion("INDIA", "NIFTY50")
    assert restored is not None
    assert restored.version_tag == "v1.0.0"


def test_moneycontrol_market_structure_signals():
    from amie.market_signals import classify_oi_buildup, compute_market_structure_signals

    assert classify_oi_buildup(1.2, 3.0) == "LONG_BUILDUP"
    assert classify_oi_buildup(-1.5, 4.0) == "SHORT_BUILDUP"

    # Moneycontrol snapshot: 1058 Advances / 2201 Declines, FII +4126, DII -151
    sig = compute_market_structure_signals(
        ml_prob_up=0.45,
        advances=1058,
        declines=2201,
        fii_net_cr=4126.17,
        dii_net_cr=-150.79,
        oi_buildup="SHORT_BUILDUP",
        pcr=0.72,
    )
    assert sig["breadth_regime"] == "BEARISH_BREADTH"
    assert sig["flow_regime"] == "INSTITUTIONAL_ACCUMULATION"
    assert 0.0 < sig["blended_probability_up"] < 1.0
    assert 0.0 <= sig["conviction_score"] <= 100.0
