# PHASE 11 — Real Market Data & Production-Grade ML Prediction Engine Report

> **Date:** 19 December 2026  
> **Mode:** Paper-Only Research & Simulation (zero live broker order execution)  
> **Status:** ✅ Implemented & Verified (`46/46` targeted Phase 9 + Phase 11 tests passing)  
> **Production Readiness Verdict:** **`RESEARCH_ONLY`** (strictly gated — NOT marked `PRODUCTION_READY` because current fixtures are synthetic and OOS rows = `234 < 250`).

---

## 1. Architecture Changes

All existing Phase 9 AMIE contracts (`FEATURES`, `compute_features`, `build_dataset`, `build_classifier`, `walk_forward_validate`, `run_backtest`) were preserved unchanged while extending the engine modularly:

### Quant Engine (`tradekavach-ai/quant-engine/src/amie/`)
| Module | Purpose |
| :--- | :--- |
| [market_data.py](file:///c:/Users/Ashut/OneDrive/Desktop/Unicorn%20Bussiness/tradekavach-ai/quant-engine/src/amie/market_data.py) | Modular `HistoricalDataProvider` protocol, `CSVHistoricalProvider`, `5m`/`15m`/`1h`/`1d` cadence support, timezone normalization (`UTC`), missing-candle detection (weekend-aware on `1d`), corporate-action split/dividend adjustments, SHA-256 dataset versioning, and `assert_no_synthetic_mix()` guard. |
| [features.py](file:///c:/Users/Ashut/OneDrive/Desktop/Unicorn%20Bussiness/tradekavach-ai/quant-engine/src/amie/features.py) | Added `ADVANCED_FEATURES` (18 causal indicators: `return_1`, `return_5`, `momentum_10`, `ema_20/50/200_gap`, `macd_line/signal/hist`, `rsi`, `atr_fraction`, `adx`, `bb_pct_b`, `bb_width`, `vwap_gap`, `volume_ratio`, `rolling_vol_20`, and backward `merge_asof` `htf_trend`). |
| [calibration.py](file:///c:/Users/Ashut/OneDrive/Desktop/Unicorn%20Bussiness/tradekavach-ai/quant-engine/src/amie/calibration.py) | Platt scaling (`LogisticRegression`) & Isotonic regression (`IsotonicRegression`) fitted strictly on independent validation data, plus Brier score, Log Loss, Expected Calibration Error (ECE), and 10-bin reliability diagrams. |
| [regime.py](file:///c:/Users/Ashut/OneDrive/Desktop/Unicorn%20Bussiness/tradekavach-ai/quant-engine/src/amie/regime.py) | Causal `TRENDING`, `SIDEWAYS`, `HIGH_VOLATILITY`, and `LOW_VOLATILITY` classification using ADX & rolling volatility quantiles, plus per-regime accuracy/Brier/Log-Loss breakdown. |
| [training.py](file:///c:/Users/Ashut/OneDrive/Desktop/Unicorn%20Bussiness/tradekavach-ai/quant-engine/src/amie/training.py) | Separate RandomForest & XGBoost `Pipeline`s with in-fold `SimpleImputer` + `StandardScaler`, expanding walk-forward with **purging + embargo**, optional in-fold `TimeSeriesSplit` hyperparameter tuning, class-imbalance weighting, feature importance ranking, SHA-256 model versioning, and strict `assess_production_readiness()` gate. |
| [aggregator.py](file:///c:/Users/Ashut/OneDrive/Desktop/Unicorn%20Bussiness/tradekavach-ai/quant-engine/src/amie/aggregator.py) | Combines RF & XGB probabilities, regime, trend confirmation, volatility/ATR filter, disagreement guard, and risk circuit breaker into `BULLISH`, `BEARISH`, `NEUTRAL`, or `NO_TRADE` with explanations and data quality status. |
| [backtest_v2.py](file:///c:/Users/Ashut/OneDrive/Desktop/Unicorn%20Bussiness/tradekavach-ai/quant-engine/src/amie/backtest_v2.py) | Next-bar fill (`open[t+1]`), separate **spread**, **slippage**, and **commission** costs, ATR position sizing, conservative **stop-loss / take-profit**, drawdown breaker, and `allow_overlap=False` default. |
| [paper_trading.py](file:///c:/Users/Ashut/OneDrive/Desktop/Unicorn%20Bussiness/tradekavach-ai/quant-engine/src/amie/paper_trading.py) | Paper-only ledger tracking signals, open/closed positions, realized & unrealized P&L, transaction costs, win rate, profit factor, and max drawdown. |
| [monitoring.py](file:///c:/Users/Ashut/OneDrive/Desktop/Unicorn%20Bussiness/tradekavach-ai/quant-engine/src/amie/monitoring.py) | Tracks prediction PSI drift, per-feature PSI drift, accuracy/Brier degradation, and regime mix shifts with `WARNING` / `CRITICAL` alerts. |

### Backend & Database (`tradekavach-ai/backend/`)
- **ORM Models ([entities.py](file:///c:/Users/Ashut/OneDrive/Desktop/Unicorn%20Bussiness/tradekavach-ai/backend/app/models/entities.py)):** Added 9 user-isolated tables (`market_datasets`, `dataset_versions`, `ml_training_runs`, `ml_model_versions`, `ml_validation_metrics`, `ml_predictions`, `ml_prediction_explanations`, `paper_trades`, `ml_performance_metrics`).
- **Alembic Migration:** [20261219_0007_phase11_ml_engine.py](file:///c:/Users/Ashut/OneDrive/Desktop/Unicorn%20Bussiness/tradekavach-ai/backend/alembic/versions/20261219_0007_phase11_ml_engine.py) — applied cleanly to `tradekavach_dev.db` (`20261218_0006 -> 20261219_0007`).
- **FastAPI Router ([ml.py](file:///c:/Users/Ashut/OneDrive/Desktop/Unicorn%20Bussiness/tradekavach-ai/backend/app/api/routes/ml.py)):** Mounted at `/api/v1/ml` in [main.py](file:///c:/Users/Ashut/OneDrive/Desktop/Unicorn%20Bussiness/tradekavach-ai/backend/app/main.py) with JWT authentication (`Depends(get_current_user)`) and strict `user_id` isolation:
  - `GET /api/v1/ml/health`
  - `GET /api/v1/ml/data/status`
  - `POST /api/v1/ml/data/ingest`
  - `POST /api/v1/ml/train`
  - `POST /api/v1/ml/evaluate`
  - `POST /api/v1/ml/predict`
  - `GET /api/v1/ml/models`
  - `GET /api/v1/ml/models/{model_id}/performance`
  - `POST /api/v1/ml/paper-trades`
  - `GET /api/v1/ml/paper-trades`

---

## 2. Data Source Details

| Symbol | File | Timeframe | Bars | Source Type | Timezone |
| :--- | :--- | :---: | :---: | :---: | :---: |
| `NIFTY50` | `quant-engine/data/NIFTY50.csv` | `1d` | 360 | **`SYNTHETIC`** | `UTC` |
| `EURUSD` | `quant-engine/data/EURUSD.csv` | `1d` | 360 | **`SYNTHETIC`** | `UTC` |

> [!WARNING]
> **No real licensed historical market feed is connected inside this sandboxed workspace.** `CSVHistoricalProvider` supports drop-in real CSVs paired with a `.meta.json` sidecar (`{"source_name": "...", "source_type": "REAL_MARKET"}`), and `assert_no_synthetic_mix()` blocks accidental mixing of `SYNTHETIC` and `REAL_MARKET` datasets.

---

## 3. Executed Training, Walk-Forward, Calibration & Backtest v2 Results

Config: `min_train=100`, `test_size=50`, `purge_gap=2`, `embargo=2`, `confidence=0.55`, `feature_set=advanced` (18 causal features), `calibration_method=platt`, `allow_overlap=False`, `seed=42`.

| Symbol | Model | Model Version | OOS Rows | Leakage OK | Accuracy | Log Loss | Raw → Cal Brier | Cal ECE | Backtest v2 Return | PF | Trades | Win Rate | Costs | Max DD | Readiness |
| :--- | :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `NIFTY50` | `random_forest` | `NIFTY50_random_forest_8623106a2cd9` | 234 | ✅ | `55.13%` | `0.6841` | `0.2407` → `0.2446` | `0.0433` | **`+4.28%`** | `1.786` | 65 | `56.92%` | `640.74` | `1.55%` | `RESEARCH_ONLY` |
| `NIFTY50` | `xgboost` | `NIFTY50_xgboost_46c5b94c29d5` | 234 | ✅ | `56.84%` | `0.7155` | `0.2439` → `0.2458` | `0.0554` | **`+1.28%`** | `1.153` | 75 | `50.67%` | `737.02` | `2.13%` | `RESEARCH_ONLY` |
| `EURUSD` | `random_forest` | `EURUSD_random_forest_f66a9b7f97db` | 234 | ✅ | `46.15%` | `0.7113` | `0.2546` → `0.2514` | `0.0369` | **`+1.85%`** | `1.313` | 60 | `51.67%` | `353.31` | `1.22%` | `RESEARCH_ONLY` |
| `EURUSD` | `xgboost` | `EURUSD_xgboost_4714c5e198c9` | 234 | ✅ | `45.30%` | `0.7968` | `0.2867` → `0.2504` | `0.0442` | **`-1.89%`** | `0.821` | 80 | `42.50%` | `454.95` | `3.45%` | `RESEARCH_ONLY` |

---

## 4. Automated Verification Results

| Test Suite | Command | Result |
| :--- | :--- | :---: |
| **Quant Engine (Phase 9 + Phase 11)** | `PYTHONPATH=src python -m pytest -q` in `quant-engine/` | ✅ **`40 passed, 0 failed`** |
| **Backend ML & Quant API Integration** | `pytest tests/api/test_ml_api.py tests/api/test_quant_api.py -q` in `backend/` | ✅ **`6 passed, 0 failed`** |
| **Alembic Migration** | `alembic upgrade head` (`0006 -> 0007`) | ✅ **Succeeded** |

Test coverage includes: no synthetic/real mixing, weekend-aware missing candle detection, corporate action adjustments, strict feature causality (future bar perturbation invariance), Platt & Isotonic calibration + reliability diagrams, regime detection & per-regime evaluation, deterministic training reproducibility, strict production readiness gating, aggregator risk/disagreement guards, backtest v2 no-overlap & costs, paper trading realized/unrealized P&L, PSI drift & degradation alerts, FastAPI auth (`401`), and cross-user isolation (`404` / `0` rows).

---

## 5. Remaining Limitations & Next Steps

1. **Real Licensed Market Data:** Connect an authorized historical OHLCV provider (NSE/BSE data vendor for `NIFTY50`, FX vendor for `EURUSD`) with `5m`/`15m`/`1h`/`1d` real candles tagged `REAL_MARKET`.
2. **Sample Size:** At least `250+` (ideally `1,000+`) out-of-sample rows on real data are required before evaluating candidate status.
3. **Intraday Execution Realism:** `backtest_v2.py` does not yet model partial fills, bid/ask queue priority, overnight financing/swap, margin calls, or statutory Indian F&O taxes (STT/stamp/GST).
4. **Live Server Restart:** Restart the running FastAPI process (PID `13564`) so both `/api/v1/quant/*` and `/api/v1/ml/*` appear in the live server and `/docs`.
5. **Minor Deprecation Cleanups:** In `scikit-learn 1.10`, `LogisticRegression(C=1.0)` emits a deprecation warning (use `alpha`), and SQLAlchemy/FastAPI code uses `datetime.utcnow()`.

---

## 6. Production Readiness Assessment

**Current Verdict: `RESEARCH_ONLY` (Safe for Paper Simulation Only)**

| Gate | Requirement | Current Status |
| :--- | :--- | :---: |
| Real Market Data | `source_type == "REAL_MARKET"` | ❌ (`SYNTHETIC` fixtures only) |
| Out-of-Sample Depth | `>= 250` OOS rows | ❌ (`234` rows) |
| Leakage Prevention | All walk-forward purge + embargo checks passed | ✅ |
| Calibration Quality | Independent validation Platt/Isotonic + `ECE <= 0.08` | ✅ (`0.0369` – `0.0554`) |
| Realistic Costs | Spread + slippage + commission enforced | ✅ |
| Operational Monitoring | PSI drift, calibration/accuracy & regime alerts | ✅ |
| Auth & DB Persistence | JWT + user isolation + Alembic `0007` | ✅ |
