# TRADEKAVACH AI — PHASE 1: Complete System Audit Report

> **Audit Date:** 19 December 2026  
> **Auditor Role:** CTO / Senior QA Engineer / Software Architect / Technical Auditor  
> **Mode:** Read-Only Audit (zero code modifications made during this audit)  
> **Live Environment Inspected:** Backend `http://127.0.0.1:8000` (PID `13564`), Frontend `http://localhost:3000` (PID `21216`), SQLite DB `tradekavach_dev.db` (`48` tables, `92` indexes, Alembic head `20261219_0007`).

---

## 1. Test Execution Summary (Exact Verified Results)

| Suite / Check | Command Executed | Total | Passed | Failed | Skipped | Warnings | Notes |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :--- |
| **Backend (`pytest -v`)** | `.\.venv\Scripts\pytest.exe -v` | **51** | **47** | **4** | **0** | 536 | 4 security tests returned `429 Too Many Requests` due to shared global in-memory rate limiter (see `F-04`). |
| **Backend Security Standalone** | `.\.venv\Scripts\pytest.exe tests\security\test_security_hardening.py -v` | **6** | **6** | **0** | **0** | 72 | Proves all 6 security hardening controls work when not throttled by prior tests. |
| **Quant Engine (`pytest -v`)** | `PYTHONPATH=src python -m pytest -v` | **40** | **40** | **0** | **0** | 8 | Covers Phase 9 (`30`) + Phase 11 (`10`). |
| **Frontend TypeScript (`tsc`)** | `npx tsc --noEmit` | — | **Pass** | **0** | — | 0 | Zero TypeScript compile errors (`exit code 0`). |
| **Frontend Unit / E2E Tests** | *(Not configured in `package.json`)* | **0** | **0** | **0** | **0** | — | Only `dev`, `build`, `start`, `lint` scripts exist. |
| **TOTAL AUTOMATED TESTS** | *(excluding duplicate standalone re-run)* | **91** | **87** | **4** | **0** | **544** | **`95.6%`** pass rate in combined run (`100%` isolated). |

---

## 2. Module Status Matrix

| # | Module | Classification | Evidence |
| :---: | :--- | :--- | :--- |
| **1** | **TrueProfit AI** | **Working and tested** | `test_trueprofit.py` (3/3 passed), `test_parsers.py` (3/3 passed), `test_api.py` (1/1 passed). Deterministic `Decimal` FIFO, versioned NSE charge rules, provenance tracking. |
| **2** | **RiskKavach AI** | **Working and tested** | `test_risk.py` (5/5 passed), `test_risk_api.py` (2/2 passed), `test_quant_risk_integration.py` (3/3 passed). Rules, deduped alerts, cooldown, ATR sizing, drawdown breaker. |
| **3** | **TradingMirror AI** | **Working and tested** | `test_behaviour.py` (5/5 passed), `test_behaviour_api.py` (2/2 passed). Overtrading, revenge patterns, sizing CV, discipline score, journal CRUD & isolation. |
| **4** | **OptionLens AI** | **Working and tested** *(theoretical manual mode)* | `test_options.py` (7/7 passed), `test_options_api.py` (2/2 passed). Live market feeds (`zerodha_kite`, `angelone_smartapi`, `upstox_v2`) are capability-only stubs without env keys. |
| **5** | **TradeReport AI** | **Working and tested** *(scheduler not daemonized)* | `test_reports_unit.py` (4/4 passed), `test_reports_api.py` (2/2 passed). PDF/CSV/XLSX exports, scorecard, idempotent job function exist, but no live cron/beat triggers scheduled jobs. |
| **6** | **AMIE Quant Engine** | **Working and tested** *(Phase 11 `RESEARCH_ONLY`, not live in running server)* | `40/40` tests passed, `test_quant_api.py` (4/4 passed), `test_ml_api.py` (2/2 passed). Uses **synthetic** fixtures only; **not loaded** in running backend PID `13564`; **breaks Docker build** (`F-01`). |
| **—** | **Broker Integrations** | **Mock or placeholder** | `AngelOneAdapter`, `ZerodhaAdapter`, `UpstoxAdapter`, `GrowwAdapter` in `adapters/registry.py` only report capabilities & pass raw rows through; no live OAuth/API sync exists. |
| **—** | **Background Jobs (RQ)** | **Partially working** | `process_document_background()` in `workers/tasks.py` is a no-op stub that only logs `parse_status`; `execute_scheduled_report_job()` is implemented but unscheduled. |
| **—** | **Frontend Automated Tests** | **Missing** | No Jest / Vitest / Playwright / Cypress test suite exists in `frontend/package.json`. |

---

## 3. Identified Problems (Prioritized P0 → P3)

### P0 — Critical (Deployment / Crash / Data Integrity)

| ID | Problem | Affected Files | Root Cause | Recommended Fix |
| :--- | :--- | :--- | :--- | :--- |
| **`F-01`** | **Docker Backend & Worker Containers Crash on Startup (`ModuleNotFoundError: No module named 'amie'`)** | [docker-compose.yml](file:///c:/Users/Ashut/OneDrive/Desktop/Unicorn%20Bussiness/tradekavach-ai/docker-compose.yml), [docker-compose.prod.yml](file:///c:/Users/Ashut/OneDrive/Desktop/Unicorn%20Bussiness/tradekavach-ai/docker-compose.prod.yml), [backend/Dockerfile](file:///c:/Users/Ashut/OneDrive/Desktop/Unicorn%20Bussiness/tradekavach-ai/backend/Dockerfile), [backend/requirements.txt](file:///c:/Users/Ashut/OneDrive/Desktop/Unicorn%20Bussiness/tradekavach-ai/backend/requirements.txt) | `backend/Dockerfile` builds from `context: ./backend` only. Neither `quant-engine/` nor ML deps (`scikit-learn`, `xgboost`, `numpy`) are copied/installed in the image, yet `app/main.py` unconditionally imports `quant.py` and `ml.py` which import `amie.*` at module load time. | Change Docker build context to repo root (`.`), copy `quant-engine/` into the image, install `quant-engine` editable (`pip install -e ./quant-engine`), or add ML deps to `backend/requirements.txt`. |

### P1 — High (Core Availability / Missing Live Features)

| ID | Problem | Affected Files | Root Cause | Recommended Fix |
| :--- | :--- | :--- | :--- | :--- |
| **`F-02`** | **Running Live Backend Does Not Expose `/api/v1/quant/*` or `/api/v1/ml/*` (16 Endpoints Missing Live)** | Live PID `13564` (`127.0.0.1:8000`) | Server was started on `12/18/2026 10:42 PM` before Phase 9/11 routers were mounted. Live OpenAPI shows only `68` paths / `78` ops. | Restart the FastAPI process cleanly so `quant.router` (6 routes) and `ml.router` (10 routes) become live in `/docs`. |
| **`F-03`** | **No Real Historical Market Data Connected to AMIE Quant Engine** | [quant-engine/data/](file:///c:/Users/Ashut/OneDrive/Desktop/Unicorn%20Bussiness/tradekavach-ai/quant-engine/data/) | `NIFTY50.csv` and `EURUSD.csv` are synthetic 360-bar pipeline fixtures (`OOS rows = 234 < 250`). Models are strictly gated `RESEARCH_ONLY`. | Integrate authorized real OHLCV feeds (NSE/FX vendor) tagged `REAL_MARKET` with `>= 250` OOS rows (`1,000+` recommended). |
| **`F-04`** | **No `pytest` Execution Possible Without `PYTHONPATH=src` for `quant-engine`** | [quant-engine/pyproject.toml](file:///c:/Users/Ashut/OneDrive/Desktop/Unicorn%20Bussiness/tradekavach-ai/quant-engine/pyproject.toml) | `amie` package is not pip-installed editable into `backend/.venv`. Running `pytest` directly fails with `ModuleNotFoundError: No module named 'amie'`. | Run `pip install -e ./quant-engine` inside `backend/.venv`. |

### P2 — Medium (Reliability / Partial Functionality / Test Isolation)

| ID | Problem | Affected Files | Root Cause | Recommended Fix |
| :--- | :--- | :--- | :--- | :--- |
| **`F-05`** | **4 Security Tests Fail with HTTP `429` in Full Backend Suite** | [conftest.py](file:///c:/Users/Ashut/OneDrive/Desktop/Unicorn%20Bussiness/tradekavach-ai/backend/tests/conftest.py), [rate_limit.py](file:///c:/Users/Ashut/OneDrive/Desktop/Unicorn%20Bussiness/tradekavach-ai/backend/app/core/rate_limit.py) | Global `rate_limiter._memory_buckets` persists across all tests in the same pytest run (`120 req/min` per IP). Adding `test_ml_api.py` pushed total requests past `120`, masking 4 security tests. Verified `6/6` pass standalone. | Add an `autouse=True` fixture in `conftest.py` that clears `rate_limiter._memory_buckets` before each test (while keeping a dedicated rate-limit test). |
| **`F-06`** | **Dev Database Empty for Trading/Analytics/ML Modules** | `backend/tradekavach_dev.db` | Only `1` user and baseline config rows exist (`risk_rules: 1`, `cooldown_sessions: 1`, `report_schedules: 1`). All trade, P&L, journal, option, report, and ML tables have `0` rows. | Seed a demo dataset via `/api/v1/uploads/demo-dataset` for realistic manual/UI testing. |
| **`F-07`** | **Duplicate Frontend Analysis Routes** | `frontend/src/app/analyse/page.tsx`, `frontend/src/app/analysis/page.tsx` | Both `/analyse` and `/analysis` routes exist in the Next.js App Router. | Audit which route is linked in `Navbar.tsx` and redirect/consolidate the duplicate route. |
| **`F-08`** | **Live Broker Sync & Options Market Feeds Are Placeholders** | [registry.py](file:///c:/Users/Ashut/OneDrive/Desktop/Unicorn%20Bussiness/tradekavach-ai/backend/app/adapters/registry.py), [options_market_data.py](file:///c:/Users/Ashut/OneDrive/Desktop/Unicorn%20Bussiness/tradekavach-ai/backend/app/adapters/options_market_data.py) | Phase 6 OAuth/API connectors are not implemented; adapters only check env vars and pass rows through. | Keep clearly labeled as manual-upload mode until Phase 6 OAuth sync is built. |
| **`F-09`** | **Background RQ Worker Document Task Is a No-Op Stub & Scheduler Has No Runner** | [tasks.py](file:///c:/Users/Ashut/OneDrive/Desktop/Unicorn%20Bussiness/tradekavach-ai/backend/app/workers/tasks.py) | `process_document_background()` only reads `parse_status` and returns a string; no RQ scheduler / cron invokes `execute_scheduled_report_job()`. | Wire actual async parsing or remove stub if uploads remain synchronous; add a cron/scheduler worker for scheduled reports. |
| **`F-10`** | **Frontend Has Zero Automated Unit/Integration/E2E Tests** | [package.json](file:///c:/Users/Ashut/OneDrive/Desktop/Unicorn%20Bussiness/tradekavach-ai/frontend/package.json) | Only `tsc --noEmit` and `next lint` exist; no Vitest/Jest/Playwright tests. | Add Playwright smoke tests for auth, dashboard, risk, options, and reports flows. |
| **`F-11`** | **`git` CLI Not Available in Environment** | System PATH | `git` command returned `CommandNotFoundException` in PowerShell. | Install Git for Windows or add it to `PATH` for version control, diffing, and CI parity. |
| **`F-12`** | **Production `frontend` Compose Service Rebuilds on Every Container Restart** | [docker-compose.prod.yml](file:///c:/Users/Ashut/OneDrive/Desktop/Unicorn%20Bussiness/tradekavach-ai/docker-compose.prod.yml#L105) | `command: ["sh", "-c", "npm run build && npm run start"]` runs a slow Next.js build at container startup instead of build time. | Bake `npm run build` into the production Dockerfile stage. |

### P3 — Low (Deprecations & Hygiene)

| ID | Problem | Affected Files | Root Cause | Recommended Fix |
| :--- | :--- | :--- | :--- | :--- |
| **`F-13`** | **536 Deprecation Warnings in Backend Tests** | `entities.py`, `auth.py`, `deps.py`, `risk.py`, `ml.py`, `journal.py`, `privacy.py`, `pdf_report.py`, `report_export.py`, `tasks.py`, `cooldown.py` | Widespread use of deprecated `datetime.utcnow()` in Python 3.12+ instead of `datetime.now(timezone.utc)`. | Migrate to a shared `utc_now()` helper returning timezone-aware UTC datetimes. |
| **`F-14`** | **Quant Engine & ML Library Deprecation Warnings (8 warnings)** | [market_data.py](file:///c:/Users/Ashut/OneDrive/Desktop/Unicorn%20Bussiness/tradekavach-ai/quant-engine/src/amie/market_data.py), [calibration.py](file:///c:/Users/Ashut/OneDrive/Desktop/Unicorn%20Bussiness/tradekavach-ai/quant-engine/src/amie/calibration.py) | `LogisticRegression(C=1.0)` deprecated in `scikit-learn 1.10` (`alpha` preferred); `pd.Timedelta` generic unit deprecation warning in NumPy 2.5+. | Replace `C=1.0` with default/`alpha` in `calibration.py` and pin explicit timedelta units where applicable. |
| **`F-15`** | **Legacy Encryption Fallback Derived from `JWT_SECRET_KEY` in Dev** | [encryption.py](file:///c:/Users/Ashut/OneDrive/Desktop/Unicorn%20Bussiness/tradekavach-ai/backend/app/core/encryption.py#L19) | In dev/test, missing `ENCRYPTION_KEY` derives Fernet key from `JWT_SECRET_KEY` (already blocked in production). | Keep documented; ensure `.env` sets a dedicated `ENCRYPTION_KEY` even in staging. |

---

## 4. Security & Privacy Verification

- **Auth & Sessions:** JWT (`HS256`), `bcrypt` password hashing, session `jti` revocation, account lockout (5 attempts / 15 min), logout-all, and change-password all **passed standalone (`6/6`)**.
- **Upload Safety:** Extension/spoofing & NUL-byte blocking **passed standalone**. CSV formula-injection sanitization **passed**.
- **PDF & Audit Safety:** XML/HTML escaping in ReportLab PDFs **passed**. Encryption key rotation & audit redaction **passed**.
- **Privacy & Isolation:** Cross-user isolation (`404` / `0` rows) **passed across ALL 6 modules** (`api`, `behaviour`, `risk`, `options`, `reports`, `ml`).
- **Security Headers & Production Fail-Fast:** CSP, `X-Frame-Options: DENY`, `nosniff`, `Referrer-Policy`, `Permissions-Policy`, HSTS (prod), and `validate_production_secrets()` are configured in `app/main.py` and `app/core/config.py`.

---

## 5. Recommended Fix Order (Next Execution Phase)

1. **`F-01` (P0):** Fix Docker build context & install `quant-engine` + ML deps in backend/worker image.
2. **`F-04` (P1):** Install `quant-engine` editable into `backend/.venv`.
3. **`F-02` (P1):** Restart live backend server (PID `13564`) to expose `/api/v1/quant/*` and `/api/v1/ml/*`.
4. **`F-05` (P2):** Reset global `rate_limiter._memory_buckets` in `tests/conftest.py` so full `pytest` suite reports `51/51 passed`.
5. **`F-06` (P2):** Seed demo dataset in `tradekavach_dev.db` for end-to-end UI verification.
6. **`F-07` & `F-12` (P2):** Consolidate `/analyse` vs `/analysis` and move `npm run build` into Dockerfile.
7. **`F-13` & `F-14` (P3):** Clean up `datetime.utcnow()` and `scikit-learn 1.10` deprecation warnings.
8. **`F-03` (P1 Strategic):** Connect real licensed historical OHLCV data (`REAL_MARKET`) before promoting AMIE models beyond `RESEARCH_ONLY`.
