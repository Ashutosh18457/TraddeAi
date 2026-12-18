"""Comprehensive test suite for the Phase 9 Quantitative Intelligence Engine."""

from __future__ import annotations

import math

import numpy as np
import pandas as pd
import pytest
from pydantic import ValidationError

from amie.backtest import run_backtest, run_backtest_from_predictions
from amie.config import EngineConfig, load_config
from amie.data import OHLCValidationError, generate_synthetic_ohlc, validate_bars
from amie.features import FEATURES, build_dataset, calculate_atr, compute_features
from amie.risk import (
    DrawdownCircuitBreaker,
    calculate_atr_position_size,
    generate_signal,
)
from amie.validation import evaluate_model, walk_forward_validate


# ---------------------------------------------------------------------------
# 1. Configuration schema validation
# ---------------------------------------------------------------------------

def test_default_config_loads_paper_only():
    cfg = load_config("configs/default.json")
    assert cfg.mode == "paper"
    assert cfg.seed == 42
    assert cfg.eurusd_cost_bps == 1.0
    assert cfg.nifty50_cost_bps == 3.0


def test_config_rejects_live_mode():
    with pytest.raises(ValidationError, match="live trading"):
        EngineConfig(mode="live")  # type: ignore[arg-type]


def test_config_rejects_unknown_fields():
    with pytest.raises(ValidationError):
        EngineConfig.model_validate({"mode": "paper", "unexpected_field": 123})


# ---------------------------------------------------------------------------
# 2. Strict OHLC BarSource contract
# ---------------------------------------------------------------------------

def _valid_df(n: int = 40) -> pd.DataFrame:
    return generate_synthetic_ohlc("EURUSD", bars=n, seed=42)


def test_validate_bars_accepts_clean_data():
    df = _valid_df(40)
    assert len(df) == 40
    assert str(df["timestamp"].dt.tz) == "UTC"


def test_reject_missing_timezone():
    df = _valid_df(30)
    df["timestamp"] = df["timestamp"].dt.strftime("%Y-%m-%dT%H:%M:%S")
    with pytest.raises(OHLCValidationError, match="timezone"):
        validate_bars(df)


def test_reject_duplicate_timestamps():
    df = _valid_df(30)
    df.loc[5, "timestamp"] = df.loc[4, "timestamp"]
    with pytest.raises(OHLCValidationError, match="Duplicate"):
        validate_bars(df)


def test_reject_non_monotonic_timestamps_no_silent_sort():
    df = _valid_df(30)
    # Swap rows 3 and 4
    df.iloc[[3, 4]] = df.iloc[[4, 3]].values
    with pytest.raises(OHLCValidationError, match="monotonically"):
        validate_bars(df)


@pytest.mark.parametrize("bad_val", [np.nan, np.inf, -np.inf])
def test_reject_nan_and_infinite_values(bad_val):
    df = _valid_df(30)
    df.loc[10, "close"] = bad_val
    with pytest.raises(OHLCValidationError):
        validate_bars(df)


@pytest.mark.parametrize("bad_price", [0.0, -1.5])
def test_reject_zero_and_negative_prices(bad_price):
    df = _valid_df(30)
    df.loc[7, "low"] = bad_price
    with pytest.raises(OHLCValidationError, match="Negative or zero"):
        validate_bars(df)


def test_reject_high_below_low():
    df = _valid_df(30)
    df.loc[6, "high"] = 0.5
    df.loc[6, "low"] = 1.5
    with pytest.raises(OHLCValidationError, match="High price is below Low"):
        validate_bars(df)


def test_reject_high_below_open_or_close():
    df = _valid_df(30)
    df.loc[6, "high"] = min(df.loc[6, "open"], df.loc[6, "close"]) - 0.001
    df.loc[6, "low"] = min(df.loc[6, "low"], df.loc[6, "high"]) - 0.001
    with pytest.raises(OHLCValidationError, match="High price is below Open or Close"):
        validate_bars(df)


def test_reject_low_above_open_or_close():
    df = _valid_df(30)
    df.loc[6, "low"] = max(df.loc[6, "open"], df.loc[6, "close"]) + 0.001
    df.loc[6, "high"] = max(df.loc[6, "high"], df.loc[6, "low"]) + 0.001
    with pytest.raises(OHLCValidationError, match="Low price is above Open or Close"):
        validate_bars(df)


# ---------------------------------------------------------------------------
# 3. ATR-based dynamic position sizing
# ---------------------------------------------------------------------------

def test_atr_position_size_formula_and_audit():
    audit = calculate_atr_position_size(
        atr_fraction=0.01,
        risk_fraction=0.005,
        max_exposure=1.0,
        symbol="NIFTY50",
    )
    assert math.isclose(audit.raw_exposure, 0.25, rel_tol=1e-9)
    assert math.isclose(audit.capped_exposure, 0.25, rel_tol=1e-9)
    assert audit.was_capped is False
    assert audit.symbol == "NIFTY50"


def test_atr_position_size_caps_at_extreme_low_volatility():
    audit = calculate_atr_position_size(
        atr_fraction=0.0001,
        risk_fraction=0.005,
        max_exposure=1.0,
        symbol="EURUSD",
    )
    assert audit.raw_exposure > 1.0
    assert audit.capped_exposure == 1.0
    assert audit.was_capped is True


def test_atr_position_size_shrinks_at_extreme_high_volatility():
    audit = calculate_atr_position_size(
        atr_fraction=0.25,
        risk_fraction=0.005,
        max_exposure=1.0,
        symbol="NIFTY50",
    )
    assert math.isclose(audit.capped_exposure, 0.01, rel_tol=1e-9)
    assert audit.was_capped is False


@pytest.mark.parametrize("bad_atr", [0.0, -0.01, np.nan, np.inf, -np.inf])
def test_atr_position_size_rejects_invalid_atr(bad_atr):
    with pytest.raises(ValueError, match="atr_fraction"):
        calculate_atr_position_size(atr_fraction=bad_atr, risk_fraction=0.005, max_exposure=1.0)


# ---------------------------------------------------------------------------
# 4. Peak-to-equity drawdown circuit breaker
# ---------------------------------------------------------------------------

def test_drawdown_circuit_breaker_halts_and_requires_explicit_reset():
    cb = DrawdownCircuitBreaker(max_drawdown=0.10, peak_equity=100_000.0, current_equity=100_000.0)
    assert cb.update(110_000.0) is False
    assert cb.peak_equity == 110_000.0

    # Trigger at 10% below peak (99,000)
    assert cb.update(99_000.0) is True
    assert cb.halted is True
    assert len(cb.events) == 1
    assert cb.events[0].event_type == "TRIGGERED"

    # Must NOT auto-reactivate even if equity jumps back above peak
    assert cb.update(120_000.0) is True
    assert cb.halted is True

    # Reset requires reviewer and reason
    with pytest.raises(ValueError):
        cb.reset(reviewed_by="", reason="testing")

    ev = cb.reset(reviewed_by="risk-officer", reason="Reviewed risk breach")
    assert ev.event_type == "RESET"
    assert cb.halted is False


# ---------------------------------------------------------------------------
# 5. Walk-forward leakage prevention, models & determinism
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("symbol", ["EURUSD", "NIFTY50"])
@pytest.mark.parametrize("model_name", ["random_forest", "xgboost"])
def test_walk_forward_leakage_and_reproducibility(symbol, model_name):
    cfg = EngineConfig(min_train=80, test_size=40, purge_gap=2, seed=42)
    bars = generate_synthetic_ohlc(symbol, bars=240, seed=42)

    r1 = evaluate_model(bars, symbol, model_name, cfg)
    r2 = evaluate_model(bars, symbol, model_name, cfg)

    assert r1["all_leakage_checks_passed"] is True
    assert r1["overall_accuracy"] == r2["overall_accuracy"]
    assert r1["overall_log_loss"] == r2["overall_log_loss"]
    for fold in r1["folds"]:
        assert fold["train_last_label_end"] < fold["test_first_decision"]


# ---------------------------------------------------------------------------
# 6. Paper backtest execution sequence, costs & compounding equity
# ---------------------------------------------------------------------------

def test_backtest_next_open_execution_and_costs():
    bars = _valid_df(60)
    ds = build_dataset(bars)
    # Pick a single decision row t=30 with forced high UP confidence
    pred = ds.loc[[30]].copy()
    pred["probability_up"] = 0.99

    cfg = EngineConfig(
        initial_equity=100_000.0,
        confidence=0.55,
        risk_fraction=0.05,
        max_exposure=1.0,
        eurusd_cost_bps=2.0,
    )
    res = run_backtest_from_predictions(bars, pred, "EURUSD", cfg)
    assert res["metrics"]["trade_count"] == 1
    trade = res["trades"][0]

    # Exact next-open entry and open[t+2] exit
    assert trade["entry"] == float(bars["open"].iloc[31])
    assert trade["exit"] == float(bars["open"].iloc[32])
    expected_cost = trade["notional"] * (2.0 / 10_000.0) * (1.0 + trade["exit"] / trade["entry"])
    assert math.isclose(trade["cost"], expected_cost, rel_tol=1e-4)
    assert math.isclose(res["final_equity"], 100_000.0 + trade["gross_pnl"] - trade["cost"], rel_tol=1e-3)


def test_full_backtest_pipeline_cross_asset():
    cfg = EngineConfig(min_train=80, test_size=40, purge_gap=2, seed=42)
    for symbol in ("EURUSD", "NIFTY50"):
        bars = generate_synthetic_ohlc(symbol, bars=240, seed=42)
        report = run_backtest(bars, symbol, "random_forest", cfg)
        assert report["mode"] == "paper"
        assert report["symbol"] == symbol
        assert "metrics" in report["backtest"]
        assert "drawdown_curve" in report["backtest"]["metrics"]
        assert len(report["backtest"]["equity_curve"]) == report["backtest"]["metrics"]["trade_count"] + 1
