# Phase 9 — Advanced Quantitative Intelligence Engine (`amie`)

An independent, **paper-trading-only** quantitative research, ML evaluation, volatility risk management, and backtesting engine integrated with **TradeKavach AI**.

> **Non-Advisory & Paper-Only Notice:** No live broker execution, credentials, or real-money orders exist anywhere in this package. Live trading mode is strictly rejected by schema validation. Sample CSV fixtures are **synthetic** pipeline fixtures, not historical market data or proof of profitability.

---

## Key Capabilities

1. **ML Classification Pipeline (`src/amie/models.py`, `src/amie/validation.py`)**
   - Independent `RandomForestClassifier` and `XGBClassifier` models (deterministic `seed=42`, `n_jobs=1`).
   - Causal OHLC feature engineering (`return_1`, `return_5`, `ema_gap`, `volatility`, `atr_fraction`, `rsi`).
   - Purged expanding walk-forward validation enforcing `train.label_end.max() < test.index[0]` on every fold.
   - Out-of-sample `accuracy` and `log_loss` reported separately per model.
2. **ATR-Based Dynamic Position Sizing (`src/amie/risk.py`)**
   - Formula: `exposure = min(max_exposure, risk_fraction / (2 * atr_fraction))`
   - Explicit rejection of NaN, Inf, zero, or negative ATR values.
   - Immutable `PositionSizeAudit` record for every calculation.
   - Integrated into RiskKavach via `backend/app/services/risk/atr_sizing.py`.
3. **Peak-to-Equity Drawdown Circuit Breaker (`src/amie/risk.py`)**
   - Rule: `equity <= peak_equity * (1 - max_drawdown)`
   - Immediately halts new entries, preserves all trade records, tracks peak/current equity, and requires explicit `reset(reviewed_by=..., reason=...)` after risk review (no auto-reactivation).
   - Integrated into RiskKavach via `backend/app/services/risk/drawdown_breaker.py`.
4. **Strict OHLC `BarSource` Contract (`src/amie/data.py`)**
   - Rejects missing timezone, duplicate timestamps, non-monotonic timestamps, NaN/Inf, zero/negative prices, negative volume, `high < low`, `high < max(open, close)`, and `low > min(open, close)`.
   - Never silently sorts, backfills, or repairs invalid source data.
5. **Deterministic Paper Backtesting Engine (`src/amie/backtest.py`)**
   - Signal at completed `close[t]`, enter at `open[t+1]`, exit at `open[t+2]`.
   - Round-trip transaction costs (spread + slippage + commission), compounded equity, drawdown curve, accuracy, win rate, profit factor, Sharpe-like and Sortino-like metrics.
6. **Cross-Asset Architecture (`src/amie/config.py`)**
   - Symbol-agnostic config supporting `EURUSD` (`eurusd_cost_bps`, FX) and `NIFTY50` (`nifty50_cost_bps`, INDEX).

---

## Standalone Installation (No PostgreSQL / Redis / Docker / Node Required)

```powershell
cd tradekavach-ai\quant-engine
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -e ".[dev]"
```

*(On macOS/Linux: `source .venv/bin/activate`)*

---

## CLI Usage

```powershell
# Generate synthetic EURUSD & NIFTY50 fixtures (never overwrites unless --force)
amie sample --data-dir data --bars 360 --seed 42

# Strictly validate an OHLC CSV file
amie validate-data --symbol EURUSD --data-dir data
amie validate-data --symbol NIFTY50 --data-dir data

# Run purged walk-forward ML evaluation
amie evaluate --symbol EURUSD --model random_forest --data-dir data --config configs/default.json --output reports/eurusd_rf_eval.json
amie evaluate --symbol EURUSD --model xgboost --data-dir data --config configs/default.json --output reports/eurusd_xgb_eval.json
amie evaluate --symbol NIFTY50 --model random_forest --data-dir data --config configs/default.json --output reports/nifty50_rf_eval.json
amie evaluate --symbol NIFTY50 --model xgboost --data-dir data --config configs/default.json --output reports/nifty50_xgb_eval.json

# Run deterministic next-open paper backtest
amie backtest --symbol EURUSD --model random_forest --data-dir data --config configs/default.json --output reports/eurusd_rf_backtest.json
amie backtest --symbol NIFTY50 --model xgboost --data-dir data --config configs/default.json --output reports/nifty50_xgb_backtest.json
```

---

## Configuration Schema (`configs/default.json`)

Strict Pydantic validation (`extra="forbid"`, `mode="paper"` only). Unknown fields and live trading mode are rejected.

```json
{
  "mode": "paper",
  "initial_equity": 100000.0,
  "min_train": 100,
  "test_size": 50,
  "purge_gap": 2,
  "confidence": 0.55,
  "risk_fraction": 0.005,
  "max_exposure": 1.0,
  "max_drawdown": 0.1,
  "eurusd_cost_bps": 1.0,
  "nifty50_cost_bps": 3.0,
  "seed": 42
}
```

---

## TradeKavach Backend API Integration (`/api/v1/quant`)

| Method | Endpoint | Purpose |
| :--- | :--- | :--- |
| `GET` | `/api/v1/quant/health` | Confirm paper-only mode & live trading disabled |
| `POST` | `/api/v1/quant/validate-data` | Strict OHLC `BarSource` validation |
| `POST` | `/api/v1/quant/position-size` | ATR dynamic position sizing + audit record |
| `POST` | `/api/v1/quant/drawdown-check` | Peak-to-equity drawdown circuit breaker check |
| `POST` | `/api/v1/quant/evaluate` | Purged walk-forward ML evaluation |
| `POST` | `/api/v1/quant/backtest` | Deterministic next-open paper backtest |

---

## Known Limitations

- Sample fixtures (`data/EURUSD.csv`, `data/NIFTY50.csv`) are **synthetic**; real licensed historical bars should be supplied for research.
- Probabilities from `RandomForestClassifier` and `XGBClassifier` are **uncalibrated**.
- No stop-loss/take-profit intrabar execution, margin, taxes, lot-size rounding, financing, or partial-fill modeling inside the paper backtester.
- `drawdown` is measured at trade exits only; intrabar drawdown can exceed exit-measured drawdown.
- ATR position sizing is a volatility proxy, **not** a guaranteed maximum loss.
