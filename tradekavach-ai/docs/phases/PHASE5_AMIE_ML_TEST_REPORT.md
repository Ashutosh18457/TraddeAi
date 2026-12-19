# TRADEKAVACH AI — PHASE 5: AMIE Quant Engine & ML Prediction QA Report

> **Date:** 19 December 2026  
> **Scope:** Data Validation, Feature Causality, RF & XGBoost Independent QA, Purged+Embargoed Walk-Forward, Prediction Quality & Calibration, Backtesting v2, Real Data Blocker Check & Production Acceptance Gate  
> **No Live Trading / Broker Orders:** Confirmed (`mode = "paper"`, `live_trading_enabled = false`)  
> **Model Acceptance Verdict:** **`RESEARCH_ONLY`** *(Strictly NOT `PRODUCTION_READY` — real market data blocker + regime instability + OOS depth `< 250`.)*

---

## 1. Real Market Data Blocker

- **Files in `quant-engine/data/`:** `EURUSD.csv` (360 bars), `NIFTY50.csv` (360 bars).
- **Real `.meta.json` sidecars present:** `[]` (none).
- **Status:** **`BLOCKER`** — No licensed real historical OHLCV dataset is available in this workspace. Both datasets remain explicitly labeled **`SYNTHETIC`** and are **never** substituted or labeled as `REAL_MARKET`.

---

## 2. Independent Model Performance Matrix (OOS, Purged + Embargoed Walk-Forward)

Config: `min_train = 100`, `test_size = 50`, `purge_gap = 2`, `embargo = 2`, `feature_set = advanced` (18 causal features), `calibration = platt`, `allow_overlap = False`, `seed = 42`.

| Metric | `NIFTY50` RF | `NIFTY50` XGB | `EURUSD` RF | `EURUSD` XGB |
| :--- | :---: | :---: | :---: | :---: |
| **Source Type** | `SYNTHETIC` | `SYNTHETIC` | `SYNTHETIC` | `SYNTHETIC` |
| **Model Version** | `NIFTY50_random_forest_8623106a2cd9` | `NIFTY50_xgboost_46c5b94c29d5` | `EURUSD_random_forest_f66a9b7f97db` | `EURUSD_xgboost_4714c5e198c9` |
| **Bars / Missing Candles** | `360 / 0` | `360 / 0` | `360 / 0` | `360 / 0` |
| **Folds / OOS Rows** | `5 / 234` | `5 / 234` | `5 / 234` | `5 / 234` |
| **All Leakage Checks Passed** | ✅ `true` | ✅ `true` | ✅ `true` | ✅ `true` |
| **Accuracy** | `0.5513` | `0.5684` | `0.4615` | `0.4530` |
| **Precision** | `0.5000` | `0.5189` | `0.4497` | `0.4459` |
| **Recall** | `0.5048` | `0.5238` | `0.6036` | `0.6306` |
| **F1 Score** | `0.5024` | `0.5213` | `0.5154` | `0.5224` |
| **Log Loss (Raw)** | `0.6841` | `0.7155` | `0.7113` | `0.7968` |
| **Brier Score (Raw → Calibrated)** | `0.2453` → `0.2446` | `0.2575` → `0.2458` | `0.2588` → `0.2514` | `0.2967` → `0.2504` |
| **Calibrated ECE** | `0.0433` | `0.0554` | `0.0369` | `0.0442` |
| **Confusion Matrix `[[TN,FP],[FN,TP]]`** | `[[76, 53], [52, 53]]` | `[[78, 51], [50, 55]]` | `[[41, 82], [44, 67]]` | `[[36, 87], [41, 70]]` |
| **Backtest v2 Return** | **`+4.28%`** | **`+1.28%`** | **`+1.85%`** | **`-1.89%`** |
| **Trades / Win Rate** | `65 / 56.92%` | `75 / 50.67%` | `60 / 51.67%` | `80 / 42.50%` |
| **Profit Factor** | `1.7859` | `1.1533` | `1.3128` | `0.8212` |
| **Total Costs (Spread+Slip+Comm)** | `640.74` | `737.02` | `353.31` | `454.95` |
| **Max Drawdown / Halted** | `1.55% / false` | `2.13% / false` | `1.22% / false` | `3.45% / false` |
| **Readiness Status** | **`RESEARCH_ONLY`** | **`RESEARCH_ONLY`** | **`RESEARCH_ONLY`** | **`RESEARCH_ONLY`** |

---

## 3. Market Regime Stability Breakdown (Key QA Finding)

| Symbol / Model | `TRENDING` Acc (n) | `SIDEWAYS` Acc (n) | `HIGH_VOLATILITY` Acc (n) | `LOW_VOLATILITY` Acc (n) |
| :--- | :---: | :---: | :---: | :---: |
| **`NIFTY50` RF** | **`40.0%`** (`40`) | `50.0%` (`48`) | `64.0%` (`75`) | `57.7%` (`71`) |
| **`NIFTY50` XGB** | **`40.0%`** (`40`) | `62.5%` (`48`) | `64.0%` (`75`) | `54.9%` (`71`) |
| **`EURUSD` RF** | **`37.0%`** (`27`) | `47.2%` (`36`) | `46.4%` (`97`) | `48.6%` (`74`) |
| **`EURUSD` XGB** | **`40.7%`** (`27`) | `41.7%` (`36`) | `45.4%` (`97`) | `48.6%` (`74`) |

> [!IMPORTANT]
> **Regime Instability Detected:** Every single model underperforms (`37.0%–40.7%` accuracy) in **`TRENDING`** regimes — proving why a single model cannot be assumed reliable across regimes and why `RESEARCH_ONLY` gating is working properly.

---

## 4. Automated Test Verification

- **`quant-engine` full suite (no `PYTHONPATH`):** **`40 / 40` passed** (`30` Phase 9 + `10` Phase 11) covering:
  - OHLC validation (timezone, duplicates, non-monotonic, NaN/Inf, negative prices, invalid bounds, missing candles, corporate actions, synthetic/real separation)
  - Causal features (future-bar perturbation invariance)
  - Reproducibility (`seed=42`, `n_jobs=1`), purged + embargoed walk-forward leakage assertions
  - Platt & Isotonic calibration, Brier, ECE, reliability diagrams
  - Backtest v2 next-bar execution, spread/slippage/commission, SL/TP, no-overlap, drawdown circuit breaker
  - Paper trading P&L & PSI drift monitoring

---

## 5. Identified Limitations & Gaps

1. **P1 — Real Market Data Blocker:** No licensed `REAL_MARKET` dataset connected yet.
2. **P2 — Binary Model Artifact Persistence:** DB stores `MLModelVersion` metadata, SHA-256 fingerprint, metrics, and feature importances, but serialized model binaries (`joblib` / ONNX) are not yet persisted/loaded for live inference serving.
3. **P2 — Regime Instability:** All 4 models struggle in `TRENDING` markets (`37%–41%` accuracy).
4. **P2 — Insufficient OOS Depth:** `234 < 250` OOS rows on current 360-bar fixtures.
5. **P3 — Execution Realism:** `backtest_v2.py` does not yet simulate partial fills, overnight financing/swap, margin, or statutory Indian F&O taxes.

---

## 6. Model Acceptance Gate Verdict

| Criterion | Required | Status |
| :--- | :---: | :---: |
| Leakage-free validation (purge + embargo) | All folds pass | ✅ |
| Independent out-of-sample evaluation | `>= 250` real rows | ❌ (`234` synthetic) |
| Calibration assessment (Platt/Isotonic) | Independent split + ECE `<= 0.08` | ✅ (`0.0369`–`0.0554`) |
| Transaction-cost-aware backtesting | Spread + slippage + commission | ✅ |
| Stability across market regimes | No severe collapse | ❌ (`TRENDING` = `37%–41%`) |

**Final Verdict: `RESEARCH_ONLY` (Paper Simulation Only — Do NOT deploy for live trading advice or execution.)**
