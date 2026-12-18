# Phase 9 Report — Advanced Quantitative Intelligence Engine

**Status:** Completed & Verified (Paper-Trading Research Only)  
**Date:** 2026-12-18  

> **Compliance & Synthetic Data Notice:** No live trading, broker order execution, or credentials exist in Phase 9. Live trading mode is strictly rejected by `EngineConfig`. All sample CSV fixtures (`data/EURUSD.csv`, `data/NIFTY50.csv`) are **synthetic pipeline fixtures** and do not represent real market performance or investment recommendations.

---

## 1. Delivered Components

### Standalone Engine (`tradekavach-ai/quant-engine/`)
Runs independently with **no PostgreSQL, Redis, Docker, or Node.js required**.

| File | Responsibility |
| :--- | :--- |
| `pyproject.toml` | Standalone package metadata & `amie` CLI entry point |
| `configs/default.json` | Strict default config (`mode="paper"`, `seed=42`, `eurusd_cost_bps=1.0`, `nifty50_cost_bps=3.0`) |
| `src/amie/config.py` | Immutable Pydantic v2 schema (`extra="forbid"`, rejects live mode, cross-asset `InstrumentConfig`) |
| `src/amie/data.py` | `BarSource` protocol, `CSVBarSource`, strict OHLC validator (never silently sorts/repairs/backfills) |
| `src/amie/features.py` | Shared causal features (`return_1`, `return_5`, `ema_gap`, `volatility`, `atr_fraction`, `rsi`) + ATR + `label_end` |
| `src/amie/models.py` | Independent `RandomForestClassifier` & `XGBClassifier` factories (`seed=42`, `n_jobs=1`) |
| `src/amie/risk.py` | ATR dynamic position sizing + `PositionSizeAudit` + stateful `DrawdownCircuitBreaker` (explicit reset required) |
| `src/amie/validation.py` | Purged expanding walk-forward validation enforcing `train.label_end.max() < test.index[0]` |
| `src/amie/backtest.py` | Deterministic next-open paper backtester (`close[t]` → `open[t+1]` → `open[t+2]`) with full ledger & metrics |
| `src/amie/cli.py` | `amie sample`, `amie validate-data`, `amie evaluate`, `amie backtest` |
| `README.md` | Standalone setup, architecture, config schema, CLI usage & known limitations |

### TradeKavach AI Backend Integration (`tradekavach-ai/backend/`)
Preserves all existing Phase 1–8 functionality and tests without regressions.

| File | Responsibility |
| :--- | :--- |
| `app/services/risk/atr_sizing.py` | ATR dynamic position sizing integrated into RiskKavach with audit log records |
| `app/services/risk/drawdown_breaker.py` | Peak-to-equity drawdown circuit breaker emitting `DRAWDOWN_CIRCUIT_BREAKER` `RiskAlertCandidate` |
| `app/services/risk/risk_engine.py` | Extended `evaluate_risk_profile(...)` with backwards-compatible optional params |
| `app/services/quant/engine_bridge.py` | Thin bridge importing `amie` from `quant-engine/src` |
| `app/api/routes/quant.py` | New `/api/v1/quant/*` FastAPI endpoints (`health`, `validate-data`, `position-size`, `drawdown-check`, `evaluate`, `backtest`) |
| `app/main.py` | Registered `quant.router` under `/api/v1` with existing rate-limit & security middleware |

---

## 2. Automated Test Verification

Executed with real `pytest` runs (zero skipped, zero failed):

| Test Suite | Command | Result |
| :--- | :--- | :---: |
| Standalone `quant-engine` | `pytest -q` (`tests/test_quant_engine.py`) | **30 passed** |
| TradeKavach Backend (existing + new API) | `pytest -q` (`tests/`) | **49 passed** (42 existing + 3 RiskKavach + 4 `/api/v1/quant` API) |
| **Total** | | **79 passed, 0 failed** |

Coverage verified across:
- Strict config validation (rejects unknown fields, rejects `mode="live"`, enforces `seed=42`).
- Strict OHLC `BarSource` rejection (missing TZ, duplicates, non-monotonic, NaN/Inf, zero/negative prices, high < low, high < open/close, low > open/close).
- ATR dynamic position sizing formula, extreme low/high volatility, invalid ATR handling, and audit logging.
- Peak-to-equity drawdown circuit breaker triggering, record preservation, anti-auto-reactivation, and explicit reset validation.
- Purged expanding walk-forward anti-leakage (`train_last_label_end < test_first_decision` on every fold) and deterministic reproducibility for both `RandomForestClassifier` and `XGBClassifier`.
- Next-open paper backtest execution sequence, round-trip transaction costs, compounded equity, and cross-asset FX (`EURUSD`) + Index (`NIFTY50`) compatibility.

---

## 3. Executed CLI Sample Backtest Reports (Synthetic Fixtures)

Both CSVs (`data/EURUSD.csv`, `data/NIFTY50.csv`, 360 synthetic daily UTC bars each, `seed=42`) passed `amie validate-data` with status `VALID`.

| Report File | Symbol | Model | Folds | Leakage Checks | Trades | Win Rate | Dir. Acc. | Profit Factor | Total Costs | Max DD | Return | Final Equity | Halted |
| :--- | :--- | :--- | :---: | :---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | :---: |
| `reports/eurusd_rf_backtest.json` | `EURUSD` | `random_forest` | 5 | All passed | 151 | 46.36% | 46.36% | 0.8496 | 864.76 | 2.53% | -1.53% | 98,472.20 | False |
| `reports/nifty50_xgb_backtest.json` | `NIFTY50` | `xgboost` | 5 | All passed | 197 | 51.27% | 53.30% | 1.2307 | 1,942.29 | 1.16% | +2.54% | 102,535.23 | False |

*These figures strictly validate pipeline execution on synthetic data (`seed=42`). They are not real-world returns or trading advice.*

---

## 4. Known Limitations

- Sample fixtures are synthetic; licensed historical OHLC data must be supplied for empirical strategy research.
- Classifier probabilities are uncalibrated.
- Backtest models exit-to-exit drawdown only (no intrabar stops, take-profit, margin, taxes, or partial fills).
- ATR sizing is a volatility proxy, not a guaranteed maximum-loss cap.
