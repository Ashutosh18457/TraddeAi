<div align="center">

# 🛡️ TradeKavach AI

### **The Personal Trading Risk Intelligence Platform**

**Know Your Real P&L. Understand Your Mistakes. Protect Your Trading Discipline.**

An independent, broker-agnostic trading analytics and risk-intelligence platform built for Indian retail traders — powered by deterministic financial arithmetic, behavioral analytics, and self-defined risk guardrails.

<br/>

![Next.js](https://img.shields.io/badge/Next.js-15-000000?style=for-the-badge&logo=next.js&logoColor=white)
![React](https://img.shields.io/badge/React-19-20232A?style=for-the-badge&logo=react&logoColor=61DAFB)
![TypeScript](https://img.shields.io/badge/TypeScript-5-3178C6?style=for-the-badge&logo=typescript&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-Python_3.11+-009688?style=for-the-badge&logo=fastapi&logoColor=white)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-16-4169E1?style=for-the-badge&logo=postgresql&logoColor=white)
![Redis](https://img.shields.io/badge/Redis-Workers-DC382D?style=for-the-badge&logo=redis&logoColor=white)
![Docker](https://img.shields.io/badge/Docker-Compose-2496ED?style=for-the-badge&logo=docker&logoColor=white)

<br/>

[Platform Modules](#-the-five-integrated-modules) · [Architecture](#-architecture) · [Quick Start](#-quick-start) · [API Reference](#-rest-api-overview) · [Roadmap](#-roadmap)

</div>

---

> [!IMPORTANT]
> **Non-Advisory & Compliance Notice:** TradeKavach AI does **not** provide buy/sell recommendations, stock tips, or profit guarantees, and does **not** execute orders. It does not claim automatic SEBI exemption; independent Indian securities-law and privacy review is required prior to commercial launch.

---

## ✨ Why TradeKavach AI?

Indian retail intraday and F&O traders frequently struggle with five structural gaps:

1. **Gross vs. Net Illusion** — Confusing headline P&L with true post-charge profitability.
2. **Charge Leakage** — Brokerage, STT, exchange fees, stamp duty, and GST obscure real returns.
3. **Hidden Behavioral Patterns** — Limited visibility into revenge trading, overtrading, and inconsistent position sizing.
4. **Execution-First Brokers** — Broker apps prioritize order execution over cross-broker behavioral analytics.
5. **No Discipline System** — Missing structured evaluation of historical performance and self-defined risk limits.

**Core Promise:** *We don't promise profits. We provide transparency, accountability, and clear visibility into your trading behavior.*

---

## 🧩 The Five Integrated Modules

| Module | Route | What It Does | Status |
| :--- | :--- | :--- | :---: |
| **TrueProfit Engine** | `/dashboard` | Deterministic `Decimal` Gross vs. Net P&L, FIFO trade matching, versioned statutory charge rules (`NSE_IN_2024_10_01`, `NSE_IN_2023_04_01`), contract note reconciliation & provenance tracking (`ACTUAL_IMPORTED` / `ESTIMATED_RULE` / `MIXED`) | ✅ Implemented |
| **TradingMirror AI** | `/trading-mirror` | Overtrading spikes, revenge-trading pattern detection, position-sizing CV & spikes, time-wise performance, 0–100 Discipline Score (`≥5` trades) & personal trading journal | ✅ Implemented |
| **RiskKavach** | `/risk-kavach` | User-defined daily loss limits, consecutive loss alerts, max trade-count monitoring, position-size warnings, deduplicated alerts, cooldown timer & manual pause | ✅ Implemented |
| **OptionLens AI** | `/option-lens` | European Black-Scholes-Merton Greeks, theta-decay curves, Newton-Raphson/Bisection IV solver, multi-leg expiry payoff & breakevens, 7 educational strategies & What-If scenarios | ✅ Implemented |
| **TradeReport AI** | `/trade-report` | Daily / Weekly / Monthly / Custom X-Ray reports, Performance Scorecard & history, charges leakage breakdown, PDF/CSV/XLSX exports & schedule preferences | ✅ Implemented |
| **Quant Intelligence & Global Discovery (`amie`)** | `/analyse`, `/api/v1/analyse`, `/api/v1/global`, `/api/v1/ml` | Paper-only (`RESEARCH_ONLY`) multi-market (`INDIA` & `GLOBAL`) automated ETL, 7-Agent Master Orchestrator, RF+XGBoost calibrated ensemble, GARCH(1,1) & HMM regimes, 12-bar sequence forecast, 8-horizon Global Stock Search & AI Opportunity Scanner, Champion/Challenger retraining & 1s live tick stream | ✅ Implemented *(Phase 13)* |

Additional frontend views include `/terminal`, `/ai-intelligence`, `/login`, `/register`, and `/reset-password`.

### 🔌 Automated Multi-Market Ingestion (Zero Manual Uploads)
- **Automated ETL Workers** (`amie.ingestion.scheduler` & `app.services.ml_ingestion_worker`) sync `INDIA` (NSE/BSE, IST/INR) and `GLOBAL` (NYSE/NASDAQ/LSE/TSE/HKEX/XETRA/FOREX, EST/UTC/USD) universes with strict OHLC validation and deduplication.
- **Global Security Master & Listing Discovery** (`SEC:<EXCHANGE>:<TICKER>`) tracks new listings, ticker changes, suspensions, and delistings without ticker collisions, reporting honest per-exchange data freshness (`REAL_TIME` / `HISTORICAL_ONLY` / `UNCONFIGURED`).
- **Google Finance-Inspired `/analyse` UI**: `Indian Market` | `Global Market` toggle, 1s `LIVE` UP/DOWN stock cards, 7-Agent Decision Intelligence sidebar, Performance Intelligence, Universal Fuzzy Stock Search, and Global AI Opportunity Scanner.
- Real user data (`is_demo_data=false`) is **strictly isolated** from sample demo datasets (`is_demo_data=true`).
- Verified test suite: **154 tests passing** (`67 quant-engine` + `87 backend`, `0` TypeScript errors).

---

## 🏗️ Architecture

```mermaid
flowchart LR
    subgraph Client["Frontend (Next.js 15 + React 19 + TS)"]
        UI["White Luxury Terminal UI<br/>Dashboard · Mirror · RiskKavach · OptionLens · Reports"]
    end

    subgraph API["Backend (FastAPI + SQLAlchemy 2.0)"]
        AUTH["Auth, JWT & RBAC<br/>Fernet Encryption · Rate Limiter"]
        TP["TrueProfit Engine<br/>(Decimal FIFO + Rules)"]
        TM["TradingMirror AI<br/>(Behaviour + Journal)"]
        RK["RiskKavach<br/>(Rules + Alerts + Cooldown)"]
        OL["OptionLens AI<br/>(BSM Greeks + IV + Payoff)"]
        TR["TradeReport AI<br/>(PDF / CSV / XLSX)"]
        ADP["Broker Adapters<br/>(CSV/XLSX + Optional API)"]
    end

    subgraph Data["Data & Async Layer"]
        PG[("PostgreSQL 16<br/>Alembic 0001–0007 (48 Tables)")]
        RD[("Redis<br/>Rate Limit & RQ Worker")]
    end

    UI -->|REST /api/v1| AUTH
    AUTH --> TP & TM & RK & OL & TR
    TP --> ADP
    TP & TM & RK & OL & TR --> PG
    AUTH & TR --> RD
```

### 📂 Repository Structure

```text
.
├── README.md                            # Project overview (this file)
├── TradeKavach_AI_Pitch_Blueprint.md    # Vision, market, business model & GTM blueprint
└── tradekavach-ai/
    ├── backend/                         # FastAPI, SQLAlchemy 2.0, Alembic (0001–0007), pytest
    │   ├── app/adapters/                # Broker & options market data adapters
    │   ├── app/api/routes/              # /api/v1 REST endpoints
    │   ├── app/core/                    # Config, DB, security, encryption, rate limiting
    │   ├── app/models/ & schemas/       # ORM entities & Pydantic schemas
    │   ├── app/services/                # TrueProfit, Behaviour, Risk, Options, Reports engines
    │   └── tests/                       # Unit, API & security hardening test suites
    ├── frontend/                        # Next.js 15, React 19, TypeScript, Tailwind CSS
    ├── quant-engine/                    # Standalone Phase 9 `amie` CLI, ML, OHLC validator & backtester
    │   ├── configs/default.json         # Strict paper-only config (seed=42, EURUSD & NIFTY50 costs)
    │   ├── data/                        # Synthetic OHLC pipeline fixtures (EURUSD, NIFTY50)
    │   ├── reports/                     # Generated JSON evaluation & backtest reports
    │   ├── src/amie/                    # config, data, features, models, risk, validation, backtest, cli
    │   └── tests/                       # 30 standalone unit & anti-leakage tests
    ├── docs/                            # Architecture, phase reports (2–5, 9), security audit & DR docs
    ├── scripts/                         # Windows PowerShell helpers (start-dev.ps1, run-tests.ps1)
    ├── docker-compose.yml               # Local multi-service development stack
    ├── docker-compose.prod.yml          # Production Compose configuration
    └── README.md                        # Full engineering setup & API reference
```

For the full file tree, see [PROJECT_STRUCTURE.md](./tradekavach-ai/docs/architecture/PROJECT_STRUCTURE.md).

---

## 🚀 Quick Start

All core features work **without** external broker API keys.

### Option 1: Docker Compose (Recommended)

```bash
cd tradekavach-ai
cp .env.example .env   # Set strong secrets for JWT_SECRET_KEY, POSTGRES_PASSWORD, ENCRYPTION_KEY
docker compose up --build
```

| Service | URL |
| :--- | :--- |
| Frontend App | `http://localhost:3000` |
| Backend Swagger Docs | `http://localhost:8000/docs` |
| Health Check | `http://localhost:8000/health` |

### Option 2: Manual Local Setup

**Prerequisites:** Python 3.11+, Node.js 20+, PostgreSQL 16 (or SQLite for quick runs), Redis (optional).

```bash
# Backend
cd tradekavach-ai/backend
python -m venv .venv
# Windows: .venv\Scripts\activate  |  macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
alembic upgrade head
uvicorn app.main:app --reload --port 8000

# Run tests
pytest -v
```

```bash
# Frontend (new terminal)
cd tradekavach-ai/frontend
npm install
npm run dev
```

On Windows PowerShell, you can also use the helper scripts in `tradekavach-ai/scripts/`: `start-dev.ps1` and `run-tests.ps1`.

### Option 3: Standalone Quant Engine CLI (No DB / Redis / Docker / Node Required)

```bash
cd tradekavach-ai/quant-engine
python -m venv .venv
# Windows: .venv\Scripts\activate  |  macOS/Linux: source .venv/bin/activate
pip install -e ".[dev]"

amie validate-data --symbol EURUSD --data-dir data
amie evaluate --symbol EURUSD --model random_forest --data-dir data --config configs/default.json
amie backtest --symbol NIFTY50 --model xgboost --data-dir data --config configs/default.json --output reports/nifty50_xgb_backtest.json
```

> **Verified Test Suite:** **122 passed, 0 failed** (`44` `quant-engine` tests incl. Phase 9, Phase 11 & research/persistence + `78` FastAPI backend tests incl. DB/auth/security, TrueProfit/RiskKavach oracles, Behaviour/Options oracles, TradeReport, E2E 12-step flow, and `/api/v1/quant` + `/api/v1/ml` APIs).  
> **Current Readiness Status:** **`BETA READY`** *(Paper-only / manual-upload mode; AMIE ML models remain strictly gated `RESEARCH_ONLY` until licensed `REAL_MARKET` data replaces synthetic fixtures.)*

---

## 🔐 Security & Privacy Hardening

- **Auth & Sessions:** bcrypt password hashing, JWT session tracking, logout / logout-all revocation, password reset & change-password flows with MFA readiness endpoint.
- **Data Protection:** `cryptography.fernet` field encryption, SHA-256 upload checksums, CSV formula-injection sanitization, 10 MB upload limit, and strict cross-account user isolation.
- **Controls & Transparency:** Sliding-window rate limiting (Redis with in-memory fallback), audit logs, consent records, personal data export (excluding secrets/hashes), and one-click trading-data or account deletion.

See [SECURITY_AUDIT_REPORT.md](./tradekavach-ai/docs/security/SECURITY_AUDIT_REPORT.md) and [BACKUP_AND_DISASTER_RECOVERY.md](./tradekavach-ai/docs/operations/BACKUP_AND_DISASTER_RECOVERY.md) for details.

---

## 📡 REST API Overview

Base prefix: `/api/v1` · Full interactive docs available at `/docs`.

<details>
<summary><b>Click to expand endpoint groups</b></summary>

- **Auth & Sessions:** `POST /auth/register`, `POST /auth/login`, `POST /auth/logout`, `POST /auth/logout-all`, `GET/PATCH /auth/me`, `POST /auth/password-reset/request`, `POST /auth/password-reset/confirm`, `POST /auth/change-password`, `GET /auth/mfa/status`
- **Uploads & Reconciliation:** `POST /uploads/tradebook`, `POST /uploads/demo-dataset`, `GET /uploads/documents`, `DELETE /uploads/documents/{id}`, `POST /uploads/reconcile`
- **TrueProfit Analytics:** `GET /analytics/dashboard`, `GET /analytics/trades`, `GET /analytics/trades/{id}/charges`, `POST /analytics/simulate-breakeven`
- **TradingMirror AI & Journal:** `GET /behaviour/overview`, `/overtrading`, `/revenge-patterns`, `/position-sizing`, `/win-loss`, `/time-analysis`, `/discipline-score` · `GET/POST /journal`, `PUT/DELETE /journal/{id}`
- **RiskKavach:** `GET /risk/overview`, `GET/POST /risk/rules`, `PUT/DELETE /risk/rules/{id}`, `GET /risk/alerts`, `POST /risk/alerts/{id}/acknowledge`, `GET /risk/cooldown`, `POST /risk/cooldown/start`, `POST /risk/cooldown/end`
- **OptionLens AI:** `GET /options/health`, `POST /options/greeks`, `/theta-decay`, `/implied-volatility`, `/payoff`, `/scenario`, `GET /options/strategies`, `POST /options/strategies/simulate`, `GET/POST /options/history`
- **TradeReport AI:** `GET /reports/overview`, `POST /reports/generate`, `POST /reports/custom`, `GET /reports`, `GET/DELETE /reports/{report_id}`, `GET /reports/{report_id}/download`, `GET /reports/{report_id}/insights`, `GET /reports/performance-score`, `/performance-history`, `/charges-analysis`, `/behaviour-summary`, `/risk-summary`, `GET/PUT /reports/schedules`, `GET /reports/trueprofit/pdf`
- **Quantitative Intelligence (Paper Only):** `GET /quant/health`, `POST /quant/validate-data`, `POST /quant/position-size`, `POST /quant/drawdown-check`, `POST /quant/evaluate`, `POST /quant/backtest`
- **Phase 11 ML Prediction Engine (Authenticated, Paper Only):** `GET /ml/health`, `GET /ml/data/status`, `POST /ml/data/ingest`, `POST /ml/train`, `POST /ml/evaluate`, `POST /ml/predict`, `GET /ml/models`, `GET /ml/models/{model_id}/performance`, `GET/POST /ml/paper-trades`
- **Brokers & Privacy:** `GET /brokers/capabilities`, `GET/POST /brokers/accounts`, `GET /privacy/notice`, `GET /privacy/export`, `GET/POST /privacy/consents`, `DELETE /privacy/trading-data`, `DELETE /privacy/account`, `GET /privacy/audit-logs`

</details>

> **OptionLens Note:** Outputs use the European Black-Scholes-Merton formula and are explicitly labeled `THEORETICAL_BLACK_SCHOLES` — never live exchange Greeks. IV Rank / Percentile requires `>= 5` genuine user-stored `OptionMarketSnapshot` rows.

---

## 🗺️ Roadmap

- [x] **Phase 1:** TrueProfit Engine, Auth/RBAC, Multi-Broker CSV/XLSX Adapters, PDF X-Ray & Next.js Terminal
- [x] **Phase 2:** TradingMirror AI & Personal Trading Journal
- [x] **Phase 3:** RiskKavach (Rules, Deduplicated Alerts, Cooldown & Manual Pause)
- [x] **Phase 4:** OptionLens AI (BSM Greeks, Theta Decay, IV Solver, Multi-Leg Payoffs & Scenarios)
- [x] **Phase 5:** TradeReport AI (Unified Scorecards, Multi-Format Exports & Schedules)
- [x] **Phase 8:** Security & Privacy Hardening
- [x] **Phase 9:** Advanced Quantitative Intelligence Engine (`amie` CLI, ML Walk-Forward, ATR Sizing, Drawdown Circuit Breaker, Strict OHLC Validation & Paper Backtester)
- [x] **Phase 11:** Real Market Data Engine, 18 Causal Features, Platt/Isotonic Calibration, Market Regime Detection, Prediction Aggregator, Backtester v2, Paper Trading, Drift Monitoring, DB Migration `0007` & `/api/v1/ml` APIs
- [x] **QA & Audit (Phases 1–8):** Full System Audit, Infrastructure Fixes (`Dockerfile`, editable `amie`, rate-limiter test isolation, SQLite FKs, duplicate-upload `409` guard), Oracle Tests, E2E 12-Step Suite & AMIE Research Comparison/Ablation (`joblib` SHA-256 persistence)
- [ ] **Phase 6 (Roadmap):** Authorized Live Broker OAuth Sync (Zerodha, Angel One, Upstox, Groww)
- [ ] **Phase 7 (Roadmap):** Multi-Tenant B2B Prop-Desk & Fintech Partner APIs

---

## 📚 Documentation

- **[Final Development Readiness Report](./tradekavach-ai/FINAL_DEVELOPMENT_READINESS_REPORT.md)** — Complete read-only health check, module matrix & `BETA READY` verdict
- **[Production Readiness Report](./tradekavach-ai/docs/phases/TRADEKAVACH_PRODUCTION_READINESS_REPORT.md)** — Security audit, performance benchmarks & deployment blockers
- **[AMIE Prediction Improvement Report](./tradekavach-ai/docs/phases/AMIE_PREDICTION_IMPROVEMENT_REPORT.md)** — Model comparison (`LR`, `RF`, `XGB`, `SoftEnsemble`), untouched holdout & feature ablation
- **[Phase 11 ML Engine Report](./tradekavach-ai/docs/phases/PHASE11_ML_ENGINE_REPORT.md)** — Real market data schema, calibration, regimes, backtest v2 & `/api/v1/ml`
- **[Full Engineering README](./tradekavach-ai/README.md)** — Detailed setup, broker env vars, complete endpoint table & OptionLens methodology
- **[Quant Engine README](./tradekavach-ai/quant-engine/README.md)** — Standalone Phase 9 `amie` setup, CLI usage, config schema & limitations
- **[Phase Reports](./tradekavach-ai/docs/phases/)** — Complete QA & phase reports (Phases 1–9, 11)
- **[Pitch Blueprint](./TradeKavach_AI_Pitch_Blueprint.md)** — Vision, target market, business model, GTM & long-term moat

---

<div align="center">

**TradeKavach AI** — *A smarter way to understand your trading, without promising you a better market.*

</div>
