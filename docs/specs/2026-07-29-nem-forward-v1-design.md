# nem-forward v1: the forward-stack app

**Date:** 2026-07-29 · **Status:** Approved (design LGTM'd)

## What it is

The third repo of the NemDash split: price forecasting, BESS dispatch
optimisation, and bid-band generation, ported (not rebuilt) from NemDash
`main` @ `2ad0332`. Own React SPA + FastAPI backend, reading the shared
NEM Postgres that `nem-ingestion` feeds.

## Scope

**Ported:**
- Backend modules: `forecaster.py` (XGBoost RRP forecaster on PASA /
  predispatch features, incl. `select_runs_at_lead`, `lead_envelope_hours`),
  `optimiser.py` (PuLP/CBC single-asset BESS arbitrage LP),
  `bid_bands.py` (parametric bid-curve calculator)
- Endpoints + response models: `/api/forecast/prices`, `/api/forecast/accuracy`,
  `/api/forecast/retrain`, `/api/forecast/status`, `/api/predispatch/prices`,
  `/api/optimise/dispatch`, `/api/bid-bands`, plus `/health`
- `scripts/train_forecaster.py`
- Frontend pages: `ForecastPage`, `DispatchPage`, `BidBandsPage` — nav
  shell, theme, api layer patterned on nem-market-watch
- Tests: `test_forecaster`, `test_optimiser`, `test_bid_bands`, the
  forward-stack endpoint tests, ported with import-path changes only

**Not in v1 (recoverable from NemDash history):**
- Unit-generation inference (`joint_inference`, `unit_inference`,
  `GenerationForecastPage`, constraint-equation ingest scripts) — v2
- Chat agent — market-watch has the live-data one; add here only if missed

## Data contract (two writers, disjoint tables)

- **Reads** ingestion-owned tables (pdpasa_data, stpasa_data,
  predispatch_price, price_data). `database.py` carries the connection
  layer + only the read methods this stack calls — recovered from NemDash
  history where market-watch dropped them (`get_pasa_forward`,
  `get_latest_predispatch_price`, training-feature queries).
- **Writes ONLY `forecast_history`** (served-forecast persistence). The
  table already exists in prod (orphaned by the split); this app re-adopts
  it and owns its DDL/migrations from now on. No other writes, ever.
- Tests-only schema mirror of the ingestion tables it reads (same
  "keep in sync with nem-ingestion" pattern as market-watch).

## Model lifecycle (ported as-is)

Train via `python -m scripts.train_forecaster` or `POST
/api/forecast/retrain` (hot-reload, no restart). Artifact lives on
ephemeral disk → retrain after every backend deploy. Known trap: retrain
POSTs during a deploy can land on the draining container and vanish —
README documents both quirks.

## Deploy

Two new services in the existing Railway project (private networking to
the shared Postgres): `forward-backend` (uvicorn, Procfile) and
`forward-frontend` (CRA build served by Caddy — **no Procfile**,
`CI=false`). Deployed via `railway up` with `source.rootDirectory`
`/backend` and `/frontend`, same as market-watch.

## Structure

Mirrors nem-market-watch: `backend/` (`app/`, `scripts/`, `tests/`,
Procfile, requirements), `frontend/` (CRA), `dev.sh`, `Makefile`,
`README.md` stating the table-ownership contract (ingestion owns market
data; this app owns `forecast_history`; market-watch owns nothing).

## Verification

- Backend pytest + frontend jest green (test-db fixture truncates
  whatever `DATABASE_URL` points at — never a live URL)
- `python -m scripts.train_forecaster --help` runs; `from app import main` clean
- Boot check against local Postgres
- Post-deploy: retrain → serve forecast → `forecast_history` row lands
