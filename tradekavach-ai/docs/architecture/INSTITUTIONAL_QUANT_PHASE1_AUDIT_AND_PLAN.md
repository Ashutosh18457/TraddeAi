# TradeKavach AI — Institutional Quant Engine Transformation
## Phase 1: Existing Codebase Audit & Detailed Transformation Plan

> **Date:** 19 December 2026  
> **Mode:** Read-Only Audit & Plan (zero code modified yet)  
> **Baseline:** `122/122` tests passing (`44` `quant-engine` + `78` `backend`), Alembic `20261219_0007`, `BETA READY` (synthetic data only).

---

## 1. Existing Architecture & Dependency Reality

Currently TradeKavach AI is structured as a **web-app-centric monorepo** with an embedded standalone research package (`quant-engine`):

```text
tradekavach-ai/
├── frontend/              # Next.js 15 / React 19 UI (consumer, not engine core)
├── backend/               # FastAPI + SQLAlchemy (48 tables) + RQ + ReportLab
│   ├── app/services/      # TrueProfit, RiskKavach, TradingMirror, OptionLens, TradeReport
│   ├── app/services/quant/engine_bridge.py   # Imports `amie` into FastAPI
│   └── app/api/routes/{quant,ml}.py          # Optional REST surface
└── quant-engine/          # Standalone `tradekavach-amie-quant` (`src/amie/`) — 18 modules
    ├── data.py, market_data.py
    ├── features.py, regime.py
    ├── models.py, calibration.py, training.py, validation.py, research.py
    ├── aggregator.py, monitoring.py
    ├── backtest.py, backtest_v2.py, paper_trading.py, risk.py
    └── config.py, cli.py, __init__.py
```

**Good News:** `quant-engine` (`amie`) **already has zero FastAPI/SQLAlchemy/Next.js dependencies** — external web apps already consume it rather than vice versa.

---

## 2. Environment & Dependency Inventory (Verified Live)

| Library | Installed in `backend/.venv`? | Role |
| :--- | :---: | :--- |
| `numpy`, `pandas`, `scipy` | ✅ Yes | Core numeric, OHLCV, optimization (`scipy.optimize`) |
| `scikit-learn`, `xgboost`, `joblib` | ✅ Yes | Classical ML, GBDT, artifact persistence |
| `lightgbm` | ❌ No | Optional GBDT backend |
| `torch` / `tensorflow` | ❌ No | Deep Learning engine |
| `cvxpy` | ❌ No | Convex portfolio optimization (can use `scipy.optimize` without heavy install) |
| `structlog` | ❌ No | Structured logging (can use stdlib JSON logger with zero new dep) |
| `pyarrow` | ❌ No | Parquet columnar time-series store |

---

## 3. Audit Matrix — All 15 Required Institutional Engine Modules

| # | Required Engine Module | Current State | Existing Code (`src/amie/`) | Key Gaps |
| :---: | :--- | :---: | :--- | :--- |
| **1** | **Market Data Infrastructure** | **Partial** | `data.py`, `market_data.py` | Only CSV + synthetic fixtures. Missing Parquet store, multi-provider adapter registry, and licensed `REAL_MARKET` feed. |
| **2** | **Data Quality & Validation** | **Strong** | `data.py`, `market_data.py` | Strict OHLC, TZ, duplicate, monotonic, missing-candle & corporate-action checks exist. Missing automated outlier/spike/stale-feed detectors. |
| **3** | **Quantitative Research Engine** | **Partial** | `research.py` | Model comparison, untouched holdout & feature-group ablation exist. Missing statistical significance tests (Diebold-Mariano / bootstrap CI) & experiment registry. |
| **4** | **Feature Engineering Engine** | **Strong** | `features.py` | 18 causal indicators + backward `merge_asof` HTF trend. Missing feature registry, versioning & automated causality test harness per feature. |
| **5** | **Machine Learning Engine** | **Strong** | `models.py`, `training.py`, `research.py` | LR, RF, XGB, SoftEnsemble, in-fold `Pipeline`, purged+embargoed WF, `joblib` SHA-256 persistence. Missing `lightgbm` & automated retrain trigger hooks. |
| **6** | **Deep Learning Engine** | **Missing** | *(none)* | No `torch`/PyTorch installed. Need clean pluggable interface (`DeepModelProtocol`) + honest optional dependency guard without fabricating DL results. |
| **7** | **Probabilistic Prediction Engine** | **Strong** | `calibration.py`, `aggregator.py`, `research.py` | Platt/Isotonic calibration, Brier, ECE, reliability diagrams, abstaining `BULLISH`/`BEARISH`/`NEUTRAL`/`LOW_CONFIDENCE`/`NO_SIGNAL` outputs. |
| **8** | **Market Regime Detection** | **Partial** | `regime.py` | Causal ADX/vol regime classifier exists. Missing HMM/clustering alternative & regime-conditional model routing (`TRENDING` collapsed to `37%–41%`). |
| **9** | **Strategy Research Engine** | **Missing** | *(implicit in `backtest_v2.py`)* | No pluggable `StrategyProtocol` separating signal logic (momentum, mean-reversion, ML-gated) from backtest execution. |
| **10** | **Backtesting Engine** | **Strong** | `backtest.py`, `backtest_v2.py` | Deterministic next-bar fill, spread/slippage/commission, SL/TP, no-overlap, DD breaker. Missing multi-asset portfolio loop & event-driven order ledger. |
| **11** | **Risk Management Engine** | **Strong** | `risk.py` (+ `backend/app/services/risk/`) | ATR sizing, peak-to-equity drawdown circuit breaker with explicit manual reset. Missing VaR/CVaR, correlation/concentration caps & kill-switch state machine. |
| **12** | **Portfolio Optimization Engine** | **Missing** | *(none)* | No Mean-Variance, Risk Parity, Inverse-Volatility, or Black-Litterman allocator (`scipy.optimize` is already available!). |
| **13** | **Broker Integration & Execution Engine** | **Partial (Paper Only)** | `paper_trading.py` | In-memory paper ledger exists. Missing standardized `ExecutionAdapter` protocol, order lifecycle state machine (`NEW→FILLED→CANCELLED`), and paper-only safety lock. |
| **14** | **Model Evaluation & Continuous Learning** | **Partial** | `training.py`, `research.py` | Readiness gate & SHA-256 versioning exist. Missing formal shadow-mode evaluator, champion/challenger promotion gate (never auto-deploys unvalidated models). |
| **15** | **Monitoring & Observability** | **Partial** | `monitoring.py` | PSI drift, calibration/accuracy delta & regime shift alerts exist. Missing structured JSON logging, latency/error telemetry & health registry. |

---

## 4. Core Architectural Problems Identified

1. **Flat module layout in `src/amie/`:** 18 flat `.py` files mix data, research, training, inference, backtesting, and paper execution instead of clear subpackages enforcing strict layer separation.
2. **Missing institutional core modules:** Strategy Research, Portfolio Optimization, Order/Execution Lifecycle, Experiment Registry, VaR/CVaR Risk, and Structured Observability do not exist yet.
3. **No Deep Learning pluggable interface:** Optional PyTorch/DL boundary is absent (must never fake DL metrics when `torch` isn't installed).
4. **No regime-aware model routing:** `TRENDING` accuracy dropped to `37%–41%` across single models on synthetic data; engine needs a pluggable regime-routing/abstention policy.
5. **No real historical market data:** All quantitative validation currently runs on 360-bar synthetic fixtures (`REAL_MARKET` feed remains a hard external blocker).
6. **Minor technical debt:** `LogisticRegression(C=...)` and `pd.Timedelta` generic-unit deprecation warnings.

---

## 5. Target Engine-First Architecture

```mermaid
flowchart TB
    subgraph Core["amie (Independent Python Core — Zero Web Dependencies)"]
        DATA["amie.data_infra<br/>Providers, Quality, Versioning, Lineage"]
        FEAT["amie.features<br/>Causal Registry, MTF, Validation"]
        RES["amie.research<br/>Experiments, Ablation, Stat Tests, StrategyProtocol"]
        ML["amie.ml & amie.dl<br/>LR/RF/XGB/LGBM + Optional DL Protocol"]
        REG["amie.regimes & amie.prediction<br/>Regime Routing, Calibration, Abstention"]
        BT["amie.backtesting & amie.portfolio<br/>Event/Portfolio Backtester, Opt (InvVol/RP/MVO)"]
        RISK["amie.risk<br/>ATR, VaR/CVaR, Breaker, Kill Switch"]
        EXEC["amie.execution<br/>Paper Order FSM, ExecutionAdapter (Live Blocked)"]
        OPS["amie.lifecycle & amie.observability<br/>Champion/Challenger, PSI Drift, JSON Logging"]
    end

    CLI["CLI (amie)"] --> Core
    SDK["Python SDK (amie.sdk)"] --> Core
    API["Optional FastAPI Consumer (backend/)"] --> Core
```

**Backward Compatibility Rule:** Keep every existing top-level import (`amie.data`, `amie.features`, `amie.backtest`, `amie.backtest_v2`, `amie.training`, `amie.research`, `amie.risk`, etc.) working cleanly so **all `44` quant-engine tests and `78` backend tests continue passing without breaking consumers**.

---

## 6. 10-Phase Transformation Plan (Strict Sequential Gates)

| Phase | Deliverable | Key Concrete Work | Verification Gate |
| :---: | :--- | :--- | :--- |
| **1** | **Audit & Plan *(DONE)*** | Repository audit, dependency check, 15-module gap matrix, target plan. | This document approved. |
| **2** | **Target Architecture Spec** | Define subpackage contracts, protocols (`Strategy`, `ExecutionAdapter`, `DeepModel`, `DataStore`), and lineage schema. | Architecture spec reviewed. |
| **3** | **Core Infrastructure & Observability** | Add structured JSON logger (`observability.py`), `data_quality.py` (outlier/stale-feed checks), `experiment_registry.py` (lineage & deterministic seeds). | Unit tests green; zero web deps. |
| **4** | **Quantitative & ML Pipeline Integration** | Add statistical tests (bootstrap CI, Sharpe significance), feature-registry metadata, optional `DeepModelProtocol` (honestly gated if `torch` absent). | Unit tests + leakage assertions pass. |
| **5** | **Prediction & Regime Routing** | Build regime-conditional router (`regime_router.py`) combining calibrated ensemble probabilities + abstention when regime is unstable. | Unit tests prove safe abstention. |
| **6** | **Backtesting, Portfolio Opt & Risk** | Add `strategy.py` (`StrategyProtocol` + Momentum/MeanRev/ML strategies), `portfolio.py` (`inverse_vol`, `risk_parity`, `min_variance` via `scipy.optimize`), `risk_metrics.py` (`VaR`, `CVaR`, correlation cap). | Deterministic tests + weight-sum/risk checks pass. |
| **7** | **Execution Infrastructure (Paper Only)** | Add `execution.py` with order FSM (`NEW→SUBMITTED→FILLED/CANCELLED/REJECTED`), hard paper-only safety lock (`LiveExecutionBlockedError`), standardized `ExecutionAdapter`. | FSM & safety-lock tests pass. |
| **8** | **Continuous Learning & Governance** | Add `lifecycle.py` with champion/challenger shadow comparison, strict promotion gate (never auto-deploys unvalidated models), drift-triggered retrain request event. | Promotion & blocking tests pass. |
| **9** | **Complete Integration & SDK Testing** | Add `sdk.py` facade, end-to-end engine pipeline test (data→features→train→regime→portfolio→risk→backtest→paper-exec→lifecycle→monitor), verify full `quant-engine` + `backend` regression. | `100%` test suites pass. |
| **10** | **Production Readiness Assessment** | Benchmark suite, technical docs, deployment guide, limitations report, and final institutional readiness verdict (`INSTITUTIONAL_QUANT_READINESS_REPORT.md`). | All evidence committed honestly. |

---

## Ready to Proceed?

No code has been modified yet. Please confirm if you want me to proceed with **Phase 2 → Phase 10** incrementally (starting with **Phase 2 & 3: Architecture Contracts, Structured Logging, Data Quality & Experiment Registry**), preserving all existing `amie` and FastAPI backend tests.
