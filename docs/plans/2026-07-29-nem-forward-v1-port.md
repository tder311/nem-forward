# nem-forward v1 Port Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Port the forward stack (price forecaster, dispatch optimiser, bid bands) from NemDash `main` into the new nem-forward repo, working end-to-end against the shared Postgres.

**Architecture:** Port, not rebuild — module code moves verbatim with import-path changes only. `backend/` = FastAPI app + scripts + tests; `frontend/` = CRA SPA with three pages. Reads ingestion-owned tables; writes only `forecast_history` (owns its DDL). Repo layout mirrors `~/repos/nem-market-watch`.

**Tech Stack:** FastAPI, asyncpg, XGBoost, scikit-learn, joblib, holidays, PuLP (CBC), pandas; React CRA, Plotly, jest.

## Global Constraints

- PORT SOURCE (READ-ONLY, never modify): `/Users/tomderrick/repos/NemDash` on `main` @ `2ad0332` — `nem-dashboard-backend/` and `nem-dashboard-frontend/`.
- PATTERN SOURCE (READ-ONLY): `/Users/tomderrick/repos/nem-market-watch` — copy its repo conventions (layout, conftest/schema-mirror pattern, theme/api layer, Makefile/dev.sh shape, .gitignore).
- TARGET: `/Users/tomderrick/repos/nem-forward` (exists, git `main`, contains docs/ only).
- Ported module/page code is verbatim except import paths. No refactors, no improvements.
- Writes only to `forecast_history` — this repo owns that table's DDL (CREATE TABLE IF NOT EXISTS at startup is correct here, unlike market-watch). Zero writes to ingestion-owned tables anywhere in runtime code.
- Tests: NEVER run pytest with a live `DATABASE_URL` — the test_db fixture TRUNCATES the database it points at. Use a disposable local Postgres (`docker run --rm -e POSTGRES_PASSWORD=test -e POSTGRES_DB=nem_test -p 54329:5432 postgres:16`).
- Frontend must have NO Procfile (Railway Caddy runtime); backend keeps a `web: uvicorn app.main:app --host 0.0.0.0 --port $PORT` Procfile.
- requirements.txt derived from actual imports (xgboost, scikit-learn, joblib, holidays, pulp, pandas, numpy, asyncpg, fastapi, uvicorn, python-dotenv — verify each by grep; pytest-httpx NOT needed, no NEMWEB clients here).
- Commit style `type: description`; trailer `Co-Authored-By: Claude Fable 5 <noreply@anthropic.com>`.

---

### Task 1: Backend port

**Files:**
- Create: `backend/app/{__init__,forecaster,optimiser,bid_bands,main,models,database}.py`, `backend/scripts/{__init__,train_forecaster}.py`, `backend/run.py`, `backend/Procfile`, `backend/pytest.ini`, `backend/requirements.txt`, `backend/requirements-test.txt`, `backend/docker-compose.yml`
- Create: `backend/tests/{conftest.py,schema.sql,unit/test_forecaster.py,unit/test_optimiser.py,unit/test_bid_bands.py,unit/test_main.py,unit/test_database.py}`

**Interfaces:**
- Produces: FastAPI app `app.main:app` with routes `/`, `/health`, `/api/forecast/prices|accuracy|retrain|status`, `/api/predispatch/prices`, `/api/optimise/dispatch`, `/api/bid-bands`. Frontend (Task 2) calls these paths verbatim.

- [ ] **Step 1: Port the three modules verbatim** from source `nem-dashboard-backend/app/`: `forecaster.py`, `optimiser.py`, `bid_bands.py` → `backend/app/`, adjusting only `from .database import ...`-style relative imports (they stay relative, so likely zero changes).
- [ ] **Step 2: Build `main.py`** — start from source `nem-dashboard-backend/app/main.py` and keep ONLY: lifespan (db pool init + `_get_forecaster` singleton + retrain hot-reload block), CORS/config plumbing, and the routes listed in Interfaces (source lines ~1149-1256, 1509-1700 for forecast/predispatch/optimise/bid-bands; `/` and `/health`). Delete every other endpoint. Port matching response models into `models.py` (PriceForecastResponse, ForecastAccuracyResponse + nested types; the optimise/bid-bands endpoints return plain dicts in source — keep that).
- [ ] **Step 3: Build `database.py`** — connection layer copied from market-watch's `backend/app/database.py` (pool/init shape), then add exactly the methods the ported code calls: grep `db\.\|self\.db\.` across `forecaster.py`, `main.py` (post-trim), `train_forecaster.py` and recover each method verbatim from source `nem-dashboard-backend/app/database.py` (expect: `get_pasa_forward`, `get_latest_predispatch_price`, `insert_forecast_history`, forecast-accuracy readers, training-data queries incl. price history pulls, `insert_predispatch_prices`? — NO: predispatch INSERT belongs to ingestion; if ported code calls any insert other than `insert_forecast_history`, STOP and flag). Include `forecast_history` CREATE TABLE + index in `initialize()` (this repo owns it); no other DDL.
- [ ] **Step 4: Port `scripts/train_forecaster.py`** verbatim (import paths to `app.`).
- [ ] **Step 5: Tests** — port `test_forecaster.py`, `test_optimiser.py`, `test_bid_bands.py` verbatim; port the forecast/optimise/bid-bands endpoint tests from source `test_main.py`; build `conftest.py` + `tests/schema.sql` on the market-watch pattern (mirror ONLY the ingestion tables this app reads: `pdpasa_data`, `stpasa_data`, `predispatch_price`, `price_data`, plus real `forecast_history` DDL; header comment: "pdpasa/stpasa/predispatch_price/price_data are test-only mirrors of nem-ingestion's schema — keep in sync; forecast_history is OWNED by this repo"). Port relevant `test_database.py` classes (forecast_history insert, pasa-forward reads).
- [ ] **Step 6: Run suite** — disposable Postgres, `python -m pytest tests/unit -x -q` from `backend/` in a fresh `.venv` built from requirements files. Expected: green. Also `python -c "from app import main"` and `python -m scripts.train_forecaster --help`.
- [ ] **Step 7: Commit** — `feat: port forward-stack backend from NemDash monorepo`

### Task 2: Frontend port

**Files:**
- Create: `frontend/` — CRA scaffold copied from market-watch `frontend/` (package.json, public/, src/index.js, src/theme.js, src/api.js, src/design-tokens.css, src/App.css, setupTests, mocks) with app-name strings updated; `src/components/{ForecastPage,DispatchPage,BidBandsPage}.{js,css}` ported verbatim from source `nem-dashboard-frontend/src/components/`; new `src/App.js` with exactly three TABS: `forecast` (Price Forecast), `dispatch` (Dispatch), `bidbands` (Bid Bands).
- Create: `src/__tests__/App.test.js` — smoke test: renders, three tabs present, switching tabs mounts each page (mock api layer per market-watch mocks pattern).

**Interfaces:**
- Consumes: Task 1's API routes verbatim (`/api/forecast/prices`, `/api/forecast/accuracy`, `/api/predispatch/prices`, `/api/optimise/dispatch`, `/api/bid-bands`).

- [ ] **Step 1: Copy the market-watch frontend scaffold**, delete its components, port the three pages + CSS verbatim from source.
- [ ] **Step 2: Write `App.js`** (three-tab shell, dark-mode toggle — mirror market-watch `App.js` structure with the three new entries) and the smoke test.
- [ ] **Step 3: Run** `npm install` then `CI=true npm test -- --watchAll=false`. Expected: green. `CI=true npm run build` must also succeed (Caddy serves the build).
- [ ] **Step 4: Commit** — `feat: port forward-stack frontend (forecast, dispatch, bid bands)`

### Task 3: Repo glue + push

**Files:**
- Create: `README.md`, `Makefile`, `dev.sh`, `.gitignore` (market-watch patterns; README states: what this app is; table-ownership contract — ingestion owns market data, this app owns `forecast_history` only; model-on-ephemeral-disk + retrain-after-deploy + retrain-during-deploy-drains trap; env vars DATABASE_URL / OPENAI-free; local dev needs Postgres + optionally nem-ingestion worker).

- [ ] **Step 1: Write glue files**; `dev.sh` starts backend + frontend (no worker here).
- [ ] **Step 2: Verify** — `bash -n dev.sh`, `make -n` targets parse, README env vars exist in code.
- [ ] **Step 3: Push** — `gh repo create tder311/nem-forward --private --source . --push` from the repo dir.
- [ ] **Step 4: Commit message** — `feat: repo tooling and docs` (before push).

### Task 4: Railway deploy (controller-run, not subagent)

- [ ] Create services `forward-backend`, `forward-frontend` in project `c80ec87c-...`; set `source.rootDirectory` `/backend`, `/frontend` via the GraphQL staged-changes recipe; backend vars `DATABASE_URL=${{Postgres.DATABASE_URL}}`; frontend vars `REACT_APP_API_URL=<backend public URL>`, `CI=false`; `railway up` both; poll to SUCCESS.
- [ ] Post-deploy verification: `POST /api/forecast/retrain`, then `GET /api/forecast/prices?region=NSW1`, then confirm a `forecast_history` row landed (SQL over public URL).

## Self-Review Notes

- Spec coverage: modules/endpoints/scripts/pages/tests → Tasks 1-2; contract + lifecycle docs → Task 3; deploy + round-trip verification → Task 4. Deferred items (inference, chat) correctly absent.
- The predispatch-prices endpoint reads `predispatch_price` (ingestion-owned, read-only here) — consistent with the contract.
- Line anchors are from `2ad0332`; implementers re-grep before extracting.
