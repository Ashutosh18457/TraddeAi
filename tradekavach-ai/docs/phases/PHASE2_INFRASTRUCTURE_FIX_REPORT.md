# PHASE 2 — Infrastructure Fix Report

> **Date:** 19 December 2026  
> **Scope:** P0 `F-01`, P1 `F-04`, P1 `F-02`, and P2 `F-05`  
> **Final Status:** **`PARTIAL PASS`** *(All code, editable install, live FastAPI server, and test-isolation fixes passed `100%` — `94/94` tests green. Docker image build & container startup could not be executed locally because the Docker CLI is not installed on this Windows host.)*

---

## 1. Issues Fixed & Root Causes

| ID | Priority | Status | Root Cause | Fix Applied |
| :--- | :---: | :---: | :--- | :--- |
| **`F-01`** | **P0** | ✅ Fixed in code *(Docker runtime unverified locally)* | `backend/Dockerfile` built from `context: ./backend` only; `quant-engine/` and its ML deps (`scikit-learn`, `xgboost`, `numpy`, `libgomp1`) were absent, causing `ModuleNotFoundError: No module named 'amie'` when `app/main.py` imports `quant.py` and `ml.py`. | Changed `build.context` to `.` and `dockerfile: backend/Dockerfile` in both Compose files; updated `backend/Dockerfile` to install `libgomp1`, copy `quant-engine` to `/opt/quant-engine`, and run `pip install --no-cache-dir /opt/quant-engine`. |
| **`F-04`** | **P1** | ✅ Fixed & Verified | `tradekavach-amie-quant` (`amie`) was not installed in `backend/.venv`, and CI (`devsecops.yml`) did not install or test `quant-engine`. | Installed `quant-engine` editable (`pip install -e ./quant-engine`) in `backend/.venv` and updated `.github/workflows/devsecops.yml` to install and run `quant-engine` tests in CI. |
| **`F-02`** | **P1** | ✅ Fixed & Verified | Stale FastAPI process (PID `13564`, started `12/18/2026 10:42 PM`) was running an older OpenAPI spec (`68` paths / `78` ops) without `/api/v1/quant/*` or `/api/v1/ml/*`. | Terminated PID `13564` and restarted `uvicorn app.main:app --reload --host 127.0.0.1 --port 8000` cleanly from `backend/.venv`. Verified live OpenAPI (`83` paths / `94` ops) and HTTP responses. |
| **`F-05`** | **P2** | ✅ Fixed & Verified | Module-level `rate_limiter._memory_buckets` persisted across all pytest tests in the same 60-second window (`120 req/min`), causing 4 security tests to fail with HTTP `429`. | Added `RateLimiter.reset()` (no change to production enforcement), added an `autouse=True` `isolated_rate_limiter` fixture in `tests/conftest.py`, and added 3 regression tests (enforcement, key isolation, concurrency). |

---

## 2. Files Changed

- [backend/Dockerfile](file:///c:/Users/Ashut/OneDrive/Desktop/Unicorn%20Bussiness/tradekavach-ai/backend/Dockerfile)
- [docker-compose.yml](file:///c:/Users/Ashut/OneDrive/Desktop/Unicorn%20Bussiness/tradekavach-ai/docker-compose.yml)
- [docker-compose.prod.yml](file:///c:/Users/Ashut/OneDrive/Desktop/Unicorn%20Bussiness/tradekavach-ai/docker-compose.prod.yml)
- [.github/workflows/devsecops.yml](file:///c:/Users/Ashut/OneDrive/Desktop/Unicorn%20Bussiness/tradekavach-ai/.github/workflows/devsecops.yml)
- [backend/app/core/rate_limit.py](file:///c:/Users/Ashut/OneDrive/Desktop/Unicorn%20Bussiness/tradekavach-ai/backend/app/core/rate_limit.py)
- [backend/tests/conftest.py](file:///c:/Users/Ashut/OneDrive/Desktop/Unicorn%20Bussiness/tradekavach-ai/backend/tests/conftest.py)
- [backend/tests/security/test_rate_limiter_isolation.py](file:///c:/Users/Ashut/OneDrive/Desktop/Unicorn%20Bussiness/tradekavach-ai/backend/tests/security/test_rate_limiter_isolation.py) *(new regression suite)*

---

## 3. Exact Commands Executed & Key Evidence

1. **Docker check:**
   `docker --version` → `CommandNotFoundException` (`DOCKER_NOT_INSTALLED`).
2. **Editable install (`F-04`):**
   `.\backend\.venv\Scripts\pip.exe install -e .\quant-engine` → `Successfully installed tradekavach-amie-quant-0.1.0`.
3. **Import check without `PYTHONPATH` (`F-04`):**
   `.\.venv\Scripts\python.exe -c "import amie, amie.training, amie.market_data; print('AMIE_IMPORT_OK:', amie.__file__)"`  
   → `AMIE_IMPORT_OK: ...\quant-engine\src\amie\__init__.py`.
4. **Stop stale server & start fresh uvicorn (`F-02`):**
   `Stop-Process -Id 13564 -Force` → started daemon `.\.venv\Scripts\uvicorn.exe app.main:app --reload --host 127.0.0.1 --port 8000` (reloader PID `11472`).
5. **Live OpenAPI & HTTP checks (`F-02`):**
   - `TOTAL_PATHS: 83`, `TOTAL_OPS: 94` (up from `68` / `78`)
   - `/health` → `200 OK` `{"status":"ok","service":"TradeKavach AI","env":"development"}`
   - `/api/v1/quant/health` → `200 OK` `{"status":"ok","module":"Phase 9 Quantitative Intelligence Engine","mode":"paper","live_trading_enabled":false,...}`
   - `/api/v1/ml/health` (unauthenticated) → `401 Unauthorized` (JWT guard active)
6. **Full verification suites:**
   - Backend: `.\.venv\Scripts\pytest.exe -q` → **`54 passed, 590 warnings`** (`37.60s`)
   - Quant Engine (no `PYTHONPATH`): `python -m pytest -q` → **`40 passed, 8 warnings`** (`30.58s`)
   - Frontend: `npx tsc --noEmit` → **`exit code 0` (0 errors)**

---

## 4. Before-and-After Test Counts

| Suite | Before (Phase 1 Audit) | After (Phase 2 Fixes) | Delta |
| :--- | :---: | :---: | :---: |
| **Backend full suite (`pytest`)** | `47 passed, 4 failed` (`51` total) | **`54 passed, 0 failed`** (`54` total) | **+7 passed, -4 failed** |
| **Quant Engine suite (`pytest`)** | `40 passed` *(required `PYTHONPATH=src`)* | **`40 passed`** *(no `PYTHONPATH`)* | **Clean editable import** |
| **Frontend `tsc --noEmit`** | `0 errors` | **`0 errors`** | Unchanged (clean) |
| **Total Automated Tests** | `87 / 91` passed | **`94 / 94` passed (`100%`)** | **+7 passed** |

---

## 5. Live API Endpoint Verification

- **`/api/v1/quant/*` (6 paths):** `/backtest`, `/drawdown-check`, `/evaluate`, `/health`, `/position-size`, `/validate-data`
- **`/api/v1/ml/*` (9 paths / 10 ops):** `/data/ingest`, `/data/status`, `/evaluate`, `/health`, `/models`, `/models/{model_id}/performance`, `/paper-trades` (`GET` & `POST`), `/predict`, `/train`

---

## 6. Docker Build & Startup Evidence

> [!WARNING]
> **Unverified at Runtime:** `docker` is **not installed** on this Windows host, so `docker compose build`, backend container startup, and worker container startup **were not executed** here. Run `docker compose build backend worker && docker compose up -d` in a Docker-enabled environment or GitHub Actions CI to confirm container runtime.

---

## 7. Remaining Known Issues

1. **Docker runtime verification pending** (requires Docker engine on host/CI).
2. **`F-03` (P1 Strategic):** `NIFTY50.csv` & `EURUSD.csv` are synthetic fixtures (`RESEARCH_ONLY`).
3. **`F-06` (P2):** Dev SQLite DB has empty trade/P&L/ML tables until demo data is seeded.
4. **`F-07`–`F-15` (P2/P3):** Duplicate `/analyse` vs `/analysis` routes, stub broker/options live feeds, no-op RQ document task, no frontend tests, missing `git` on PATH, `docker-compose.prod.yml` startup `npm run build`, and `datetime.utcnow()` / `sklearn` / `pd.Timedelta` deprecation warnings.

---

## 8. Final Status

**`PARTIAL PASS`** — Every code, editable package, live server, rate-limiter isolation, and automated test criterion passed **`94 / 94` (`100%`)**. Only the Docker runtime build/startup check remains unexecuted due to Docker not being installed on this machine.
