# TradeKavach AI

**Know Your Real P&L. Understand Your Mistakes. Protect Your Trading Discipline.**

TradeKavach AI is an independent Trading Risk Intelligence Platform for Indian retail traders. It operates independently of any single broker via CSV/Excel tradebook uploads, contract note reconciliation, and optional authorized broker APIs.

> **Non-Advisory Notice:** TradeKavach AI does not provide buy/sell recommendations, stock tips, or profit guarantees. It does not claim automatic SEBI exemption; independent Indian securities-law and privacy review is required prior to commercial launch.

---

## Implemented Scope (Phase 1 Full-Stack Codebase)

- **Authentication & RBAC:** Registration, login, JWT session tracking with logout revocation, password reset flow, bcrypt password hashing, profile retrieval/updates, and strict cross-account user isolation.
- **Database & Migrations:** Normalized SQLAlchemy 2.0 schema + Alembic initial migration covering `users`, `broker_accounts`, `uploaded_documents`, `trade_fills`, `executed_trades`, `transactions`, `charges`, `daily_pnl`, `risk_rules`, `behavioral_insights`, `trading_journals`, `reports`, `audit_logs`, and `user_consent_records`.
- **TrueProfit Engine (Deterministic `Decimal` Arithmetic):**
  - Effective-date versioned statutory & brokerage schedules (`NSE_IN_2024_10_01`, `NSE_IN_2023_04_01`).
  - Segment-specific rules (`FNO_OPT`, `FNO_FUT`, `EQ_INTRADAY`, `EQ_DELIVERY`).
  - Clear provenance separation: `ACTUAL_IMPORTED` vs `ESTIMATED_RULE` vs `MIXED`.
  - FIFO trade matching, breakeven points calculation, and contract note reconciliation.
  - Real uploaded data (`is_demo_data=False`) strictly isolated from demo datasets (`is_demo_data=True`).
- **Multi-Broker Adapter Architecture:** Angel One, Zerodha, Upstox, and Groww adapters working out-of-the-box via `.csv` / `.xlsx` upload, with capability metadata indicating when official API credentials are missing.
- **Basic PDF Report:** Downloadable ReportLab `TrueProfit X-Ray` PDF.
- **Security & Privacy:** Encrypted sensitive fields (`cryptography.fernet`), SHA-256 upload checksums, CSV formula-injection sanitization, 10 MB file size limit, Redis/in-memory sliding-window rate limiting, audit logs, and one-click user trading-data deletion.
- **Frontend:** Next.js 15 + React 19 + TypeScript + Tailwind CSS White Luxury institutional terminal connected to FastAPI REST APIs (`/dashboard`, `/terminal`, `/ai-intelligence`, `/trading-mirror`, `/risk-kavach`, `/option-lens`, `/trade-report`).
- **Documentation & Scripts:** Organized under `docs/` (`architecture/`, `phases/`, `security/`, `operations/`) and Windows PowerShell helpers under `scripts/` (`start-dev.ps1`, `run-tests.ps1`). See [PROJECT_STRUCTURE.md](docs/architecture/PROJECT_STRUCTURE.md) for the full repository tree.

### Upcoming Roadmap Phases (Not Yet Built in `tradekavach-ai/`)
- **Phase 6–7:** Authorized live broker OAuth sync & multi-tenant B2B prop-desk APIs

*(Phases 1–5 + Phase 8 Security Hardening — `TrueProfit`, `TradingMirror AI`, `RiskKavach`, `OptionLens AI`, and `TradeReport AI` — are implemented across `backend/app/services/`, Alembic migrations `0001`–`0006`, and Next.js `/dashboard`, `/terminal`, `/ai-intelligence`, `/trading-mirror`, `/risk-kavach`, `/option-lens`, and `/trade-report`.)*

---

## Local Development Setup

### Option 1: Docker Compose (Recommended)

1. Copy `.env.example` to `.env` and set strong random secrets for `JWT_SECRET_KEY`, `POSTGRES_PASSWORD`, and `ENCRYPTION_KEY`:
   ```bash
   cp .env.example .env
   ```
2. Start PostgreSQL, Redis, FastAPI backend (runs `alembic upgrade head`), RQ worker, and Next.js frontend:
   ```bash
   docker compose up --build
   ```
3. Access:
   - Frontend: `http://localhost:3000`
   - Backend Swagger API Docs: `http://localhost:8000/docs`
   - Healthcheck: `http://localhost:8000/health`

### Option 2: Manual Local Setup (Without Docker)

**Prerequisites:** Python 3.11+, Node.js 20+, PostgreSQL 16 (or SQLite for quick local runs), Redis (optional for rate-limiting fallback).

1. **Backend:**
   ```bash
   cd backend
   python -m venv .venv
   # Windows: .venv\Scripts\activate | macOS/Linux: source .venv/bin/activate
   pip install -r requirements.txt
   alembic upgrade head
   uvicorn app.main:app --reload --port 8000
   ```
2. **Run Backend Unit & API Tests:**
   ```bash
   cd backend
   pytest -v
   ```
3. **Frontend:**
   ```bash
   cd frontend
   npm install
   npm run dev
   ```

---

## External Broker Credentials (Optional)

All core features work **without** external broker API keys via `.csv` / `.xlsx` uploads. To enable live API adapters in future phases, configure official partner credentials in `.env`:
- `ZERODHA_API_KEY`, `ZERODHA_API_SECRET`
- `ANGELONE_API_KEY`
- `UPSTOX_CLIENT_ID`, `UPSTOX_CLIENT_SECRET`
- `GROWW_API_TOKEN` (if/when authorized partner API access is provisioned)

---

## REST API Reference (`/api/v1`)

| Method | Endpoint | Description |
|---|---|---|
| `GET` | `/health` | Service health check |
| `POST` | `/api/v1/auth/register` | Register trader account & record consent |
| `POST` | `/api/v1/auth/login` | Authenticate & issue JWT session |
| `POST` | `/api/v1/auth/logout` | Revoke active JWT session |
| `GET` / `PATCH` | `/api/v1/auth/me` | Get or update authenticated profile |
| `POST` | `/api/v1/auth/password-reset/request` | Request password reset token |
| `POST` | `/api/v1/auth/password-reset/confirm` | Confirm reset & revoke prior sessions |
| `POST` | `/api/v1/uploads/tradebook` | Upload `.csv`/`.xlsx` tradebook (`is_demo_data=false`) |
| `POST` | `/api/v1/uploads/demo-dataset` | Load isolated sample demo dataset (`is_demo_data=true`) |
| `GET` | `/api/v1/uploads/documents` | List uploaded documents (`?is_demo=false\|true`) |
| `DELETE` | `/api/v1/uploads/documents/{id}` | Delete document & derived trades |
| `POST` | `/api/v1/uploads/reconcile` | Reconcile computed totals vs. contract note summary |
| `GET` | `/api/v1/analytics/dashboard` | Gross vs. Net P&L, charges breakdown, equity curve |
| `GET` | `/api/v1/analytics/trades` | FIFO matched round-trip trades |
| `GET` | `/api/v1/analytics/trades/{id}/charges` | Itemized charge breakdown with provenance |
| `POST` | `/api/v1/analytics/simulate-breakeven` | Pre-trade deterministic breakeven simulator |
| `GET` | `/api/v1/reports/trueprofit/pdf` | Download TrueProfit PDF report |
| `GET` | `/api/v1/reports/history` | List generated report history |
| `GET` | `/api/v1/brokers/capabilities` | List supported broker adapters & configuration status |
| `GET` / `POST` | `/api/v1/brokers/accounts` | Manage user-consented broker profiles |
| `GET` | `/api/v1/privacy/notice` | Privacy notice, retention policy & regulatory-readiness note |
| `GET` | `/api/v1/privacy/export` | Export user's personal data (excludes secrets/hashes) |
| `GET` / `POST` | `/api/v1/privacy/consents` | View or update consent records |
| `DELETE` | `/api/v1/privacy/trading-data` | Permanently delete all user trading data & raw files |
| `DELETE` | `/api/v1/privacy/account` | Delete account & anonymize retained audit trail |
| `GET` | `/api/v1/privacy/audit-logs` | View recent security audit events |
| `POST` | `/api/v1/auth/logout-all` | Revoke all active sessions across devices |
| `POST` | `/api/v1/auth/change-password` | Change password & revoke all active sessions |
| `GET` | `/api/v1/auth/mfa/status` | Report MFA readiness status |
| `GET` | `/api/v1/behaviour/overview` | Combined TradingMirror AI analytics (`is_demo`, `date_from`, `date_to`) |
| `GET` | `/api/v1/behaviour/overtrading` | Overtrading frequency & baseline spike analysis |
| `GET` | `/api/v1/behaviour/revenge-patterns` | Evidence-based post-loss escalation & rapid re-entry analysis |
| `GET` | `/api/v1/behaviour/position-sizing` | Deterministic notional sizing, CV & unusual spike metrics |
| `GET` | `/api/v1/behaviour/win-loss` | Win rate, profit factor & consecutive win/loss streaks |
| `GET` | `/api/v1/behaviour/time-analysis` | Hour-wise, day-wise, weekday & market-session breakdown |
| `GET` | `/api/v1/behaviour/discipline-score` | Transparent 0–100 Discipline Score (requires ≥5 trades) |
| `GET` | `/api/v1/journal` | List trading journal entries (date, tag, pagination filters) |
| `POST` | `/api/v1/journal` | Create journal entry with setup, reasons & tags |
| `PUT` | `/api/v1/journal/{id}` | Update owned journal entry |
| `DELETE` | `/api/v1/journal/{id}` | Delete owned journal entry |
| `GET` | `/api/v1/risk/overview` | Evaluate active risk rules & persist deduplicated alerts |
| `GET` / `POST` | `/api/v1/risk/rules` | List or create user-configurable risk rules |
| `PUT` / `DELETE` | `/api/v1/risk/rules/{id}` | Edit, enable/disable, or delete owned risk rule |
| `GET` | `/api/v1/risk/alerts` | List triggered risk alerts with resolution status |
| `POST` | `/api/v1/risk/alerts/{id}/acknowledge` | Acknowledge an open risk alert |
| `GET` | `/api/v1/risk/cooldown` | Get live cooldown countdown, pause state & history |
| `POST` | `/api/v1/risk/cooldown/start` | Start manual cooldown pause timer |
| `POST` | `/api/v1/risk/cooldown/end` | End active cooldown & manual trading pause |
| `GET` | `/api/v1/options/health` | OptionLens engine & market data provider status |
| `POST` | `/api/v1/options/greeks` | European Black-Scholes-Merton price & Greeks |
| `POST` | `/api/v1/options/theta-decay` | Time-value decay curve & expiry sensitivity |
| `POST` | `/api/v1/options/implied-volatility` | Newton-Raphson/Bisection IV solver & genuine IV rank |
| `POST` | `/api/v1/options/payoff` | Multi-leg Decimal expiry payoff & breakevens |
| `POST` | `/api/v1/options/scenario` | Hypothetical What-If spot/IV/DTE/rate scenarios |
| `GET` | `/api/v1/options/strategies` | Educational catalog of 7 multi-leg strategies |
| `POST` | `/api/v1/options/strategies/simulate` | Simulate multi-leg strategy payoff & risk profile |
| `GET` | `/api/v1/options/history` | View or save user-isolated OptionLens calculations |
| `POST` | `/api/v1/options/history` | Save OptionLens calculation snapshot |
| `GET` | `/api/v1/reports/overview` | Unified TradeReport AI overview across all 4 modules |
| `POST` | `/api/v1/reports/generate` | Generate & persist Daily, Weekly, Monthly, or Custom report |
| `POST` | `/api/v1/reports/custom` | Generate custom date-range report |
| `GET` | `/api/v1/reports` | Paginated list of generated reports |
| `GET` / `DELETE` | `/api/v1/reports/{report_id}` | Inspect or delete a generated report |
| `GET` | `/api/v1/reports/{report_id}/download` | Export report as `pdf`, `csv`, or `xlsx` |
| `GET` | `/api/v1/reports/{report_id}/insights` | Evidence-backed insights for a report |
| `GET` | `/api/v1/reports/performance-score` | Current Trading Performance Scorecard |
| `GET` | `/api/v1/reports/performance-history` | Historical scorecard trend |
| `GET` | `/api/v1/reports/charges-analysis` | Period charges breakdown & provenance |
| `GET` | `/api/v1/reports/behaviour-summary` | Period TradingMirror AI summary |
| `GET` | `/api/v1/reports/risk-summary` | Period RiskKavach summary |
| `GET` / `PUT` | `/api/v1/reports/schedules` | Manage automated daily/weekly/monthly schedule preferences |

---

## OptionLens AI: Methodology, Assumptions & Limitations

- **Pricing & Greeks Model:** Uses the European Black-Scholes-Merton formula (`math.erf` normal CDF) with inputs `spot`, `strike`, `time_to_expiry` (`days_to_expiry / 365`), `volatility`, `risk_free_rate`, and `dividend_yield`.
- **Model Assumptions:** European exercise only (no early-exercise premium), constant volatility and interest rate over the option's life, frictionless markets (payoffs exclude taxes/slippage). Outputs are explicitly labeled `THEORETICAL_BLACK_SCHOLES` — never live exchange Greeks.
- **Implied Volatility Solver:** Uses Newton-Raphson with a bracketed bisection fallback (`[1e-5, 5.0]`) after validating European no-arbitrage bounds. **IV Rank / Percentile** is computed only when `>= 5` genuine user-stored `OptionMarketSnapshot` rows exist.
- **Market Data Integration:** Powered by `OptionsMarketDataAdapter` (`backend/app/adapters/options_market_data.py`). Works 100% in `MANUAL` mode without external keys; live feeds (`ZERODHA_API_KEY`/`SECRET`, `ANGELONE_API_KEY`, `UPSTOX_CLIENT_ID`/`SECRET`) activate only when official credentials are supplied.
- **Example Greeks Request (`POST /api/v1/options/greeks`):**
  ```json
  {
    "underlying_symbol": "NIFTY",
    "spot": 24500,
    "strike": 24500,
    "option_type": "CALL",
    "volatility": 0.18,
    "risk_free_rate": 0.07,
    "days_to_expiry": 14
  }
  ```
