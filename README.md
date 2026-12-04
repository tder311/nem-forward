# NEM Forward

A React + FastAPI app for the forward side of the NEM (Australian National
Electricity Market): a price forecaster, a single-asset BESS dispatch
optimiser, and a parametric bid-band generator.

This repo was extracted from the NemDash monorepo (`nem-dashboard-backend` /
`nem-dashboard-frontend`) to separate the forward stack from continuous
NEMWEB ingestion and from the live market-watching dashboard
([`nem-market-watch`](../nem-market-watch)).

## What it does

- **Price Forecast** — an XGBoost model predicts RRP across the forecast
  horizon from PASA/predispatch features, with quantile heads for
  uncertainty bands and rolling forecast-accuracy tracking.
- **Dispatch** — a PuLP/CBC linear program optimises a single-asset BESS's
  charge/discharge schedule against forecast (or predispatch) prices.
- **Bid Bands** — turns a dispatch schedule into parametric price/quantity
  bid curves across a price grid.

## Table-ownership contract

Three services share one Postgres database, split by table:

| Service | Owns (writes + DDL) | Reads |
|---|---|---|
| `nem-ingestion` | all NEMWEB market-data tables (`price_data`, `pdpasa_data`, `stpasa_data`, `predispatch_price`, …) | — |
| `nem-market-watch` | nothing | ingestion-owned tables |
| **`nem-forward` (this repo)** | **`forecast_history`** | `pdpasa_data`, `stpasa_data`, `predispatch_price`, `predispatch_is_price`, `price_data` |

This app **reads** `pdpasa_data`, `stpasa_data`, `predispatch_price` (PD7Day),
`predispatch_is_price` (30-min PREDISPATCH, chart overlay only), and
`price_data` (all owned and written by `nem-ingestion`) to build forecasts
and run the optimiser. It **writes only `forecast_history`** — the table
that persists served forecasts — and owns that table's DDL:
`app/database.py`'s `initialize()` runs `CREATE TABLE IF NOT EXISTS
forecast_history` (plus its index) at startup. That is the one exception to
the "read-only" pattern shared with `nem-market-watch`; no other writes
happen anywhere in this repo's runtime code.

```
┌─────────────────┐        ┌───────────────────┐        ┌──────────────────┐
│   nem-ingestion   │        │  nem-market-watch   │        │   nem-forward (this)│
│ sole writer for  │        │  read-only          │        │  reads market data;│
│  market-data     │        │                     │        │  writes forecast_ │
│  tables          │        │                     │        │  history only     │
└────────┬─────────┘        └──────────┬──────────┘        └─────────┬────────┘
         │ writes                      │ reads                       │ reads + writes
         ▼                             ▼                             ▼
┌───────────────────────────────────────────────────────────────────────────┐
│                            PostgreSQL Database                            │
└───────────────────────────────────────────────────────────────────────────┘
```

## Model lifecycle — read this before deploying

The trained price-forecaster artifact (`backend/models/price_forecaster.joblib`
by default, see `app/forecaster.py`'s `default_model_path()`, overridable via
`FORECAST_MODEL_PATH`) lives **on the backend container's ephemeral disk**.
It is never checked into git (`.gitignore`d) and never persisted to a volume.

Two traps follow from that:

1. **The model does not survive a deploy.** Every new deploy starts with no
   trained model on disk. You must retrain after every deploy — either
   `POST /api/forecast/retrain` (background job, hot-swaps the in-process
   model when done; poll `GET /api/forecast/status`) or, from a shell on the
   box / against the same `DATABASE_URL`, `python -m scripts.train_forecaster`.
2. **A retrain triggered mid-deploy can vanish.** If you `POST
   /api/forecast/retrain` while a new deploy is rolling out, the request can
   land on the old container that's being drained and killed — the trained
   artifact (and the hot-swapped in-memory model) disappears with it. Always
   retrain *after* confirming the new deploy is live and serving, not during
   the rollout window.

## Local development

Prerequisites: Python 3.8+, Node.js, and a PostgreSQL instance (or Docker to
run one via `docker-compose`).

```bash
make install       # installs backend + frontend deps
make dev           # starts Postgres (if Docker is available), backend, and frontend
```

`make dev` runs `./dev.sh`, which starts **only the backend and frontend** —
there is no ingestion worker in this repo. Without `nem-ingestion`'s worker
running against the same `DATABASE_URL`, the app will come up cleanly but
the forecast/dispatch/bid-bands pages will show no data (empty reads, not
errors). To see real data locally, also run the `nem-ingestion` worker
pointed at the same database.

The price forecaster also ships untrained locally until you train it once:

```bash
make retrain       # or: cd backend && python -m scripts.train_forecaster
```

Individual targets: `make run-backend`, `make run-frontend`, `make db` /
`make db-stop`. Run `make help` for the full list.

## Environment variables

Set in `backend/.env` (copy from `backend/.env.example`):

| Variable | Purpose |
|---|---|
| `DATABASE_URL` | PostgreSQL connection string (required) |
| `ALLOWED_ORIGINS` | Comma-separated CORS origins (default `http://localhost:3000,http://localhost:8050`) |
| `FORECAST_MODEL_PATH` | Optional override for the trained-model artifact path (default `backend/models/price_forecaster.joblib`) — see "Model lifecycle" above |
| `HOST`, `PORT`, `RELOAD`, `LOG_LEVEL` | Uvicorn server config (`run.py`) |

The frontend reads `REACT_APP_API_URL` (optional; defaults to same-origin
`/api` via the CRA dev proxy in `frontend/package.json`).

There is no OpenAI/chat dependency in this repo — that lives in
`nem-market-watch`.

## Tests

**Backend** (from `backend/`):

```bash
python -m pytest tests/unit -x -q
```

Requires `DATABASE_URL` pointing at a **disposable** test database — the
`test_db` fixture applies a tests-only schema mirror (`tests/schema.sql`,
kept in sync with `nem-ingestion`'s real DDL for the tables this app reads,
plus the real `forecast_history` DDL this app owns) and **TRUNCATEs every
table it seeds before each test**. Never export a live/shared `DATABASE_URL`
before running pytest. `make db` starts a disposable local Postgres via
`docker-compose.yml` if you don't have one — e.g.:

```bash
docker run --rm -e POSTGRES_PASSWORD=test -e POSTGRES_DB=nem_test -p 54329:5432 postgres:16
```

**Frontend** (from `frontend/`):

```bash
npm install
CI=true npm test -- --watchAll=false
```

## Repo layout

- `backend/app/main.py` — FastAPI app: forecast/predispatch/optimise/bid-band
  endpoints, plus `/` and `/health`
- `backend/app/forecaster.py` — XGBoost price forecaster (train, predict,
  quantile heads, accuracy tracking)
- `backend/app/optimiser.py` — PuLP/CBC single-asset BESS dispatch LP
- `backend/app/bid_bands.py` — parametric bid-curve calculator
- `backend/app/database.py` — connection pool + the read queries this stack
  calls, plus `forecast_history`'s DDL and insert (the only write path)
- `backend/app/models.py` — Pydantic response models
- `backend/scripts/train_forecaster.py` — CLI entry point for retraining
- `backend/tests/schema.sql` — test-only schema mirror for the pytest
  fixtures (ingestion tables) + the real `forecast_history` DDL
- `frontend/` — the React SPA (Create React App): Price Forecast, Dispatch,
  Bid Bands tabs
