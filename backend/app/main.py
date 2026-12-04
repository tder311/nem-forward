from fastapi import FastAPI, HTTPException, Query, BackgroundTasks
from fastapi.middleware.cors import CORSMiddleware
from contextlib import asynccontextmanager
from datetime import datetime
from typing import Literal, Optional
import math
import os
import logging

from .database import NEMDatabase
from .models import (
    PriceForecastResponse,
    ForecastAccuracyResponse,
)
from .forecaster import (
    REGIONS,
    HORIZON_INTERVALS,
    PriceForecaster,
    generate_forecast,
    default_model_path,
    forecast_price_series,
    load_forecast_accuracy,
    train_and_save,
)
from .optimiser import DispatchInputs, optimise_dispatch
from .bid_bands import compute_bid_curves, DEFAULT_PRICE_GRID, derived_grid, forecast_kink_grid
import asyncio

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# Global variables
db: NEMDatabase = None
_forecaster: Optional[PriceForecaster] = None


def _get_forecaster() -> Optional[PriceForecaster]:
    """Lazily load the trained price model from disk (cached after first load)."""
    global _forecaster
    if _forecaster is None:
        path = default_model_path()
        if os.path.exists(path):
            _forecaster = PriceForecaster.load(path)
    return _forecaster


def _json_safe(value):
    """Replace non-finite floats (NaN/inf) with None, recursively.

    Training metrics can contain NaN (e.g. an empty validation fold) and
    FastAPI's JSON encoder rejects non-finite floats."""
    if isinstance(value, float) and not math.isfinite(value):
        return None
    if isinstance(value, dict):
        return {k: _json_safe(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_json_safe(v) for v in value]
    return value


# In-process state for the retrain-on-demand flow (fire-and-poll).
_training_state: dict = {
    "status": "idle",  # idle | running | done | error
    "started_at": None,
    "finished_at": None,
    "metrics": None,
    "n_rows": None,
    "error": None,
}


async def _run_retrain(days: int):
    """Background task: retrain, hot-swap the cached model, record status."""
    global _forecaster
    _training_state.update(status="running", started_at=datetime.now().isoformat(),
                           finished_at=None, error=None)
    try:
        result = await train_and_save(db, days=days)
        _forecaster = result["model"]  # hot-reload — no restart needed
        _training_state.update(status="done", finished_at=datetime.now().isoformat(),
                               metrics=_json_safe(result["metrics"]), n_rows=result["n_rows"], error=None)
        logger.info(f"Retrain complete: {result['n_rows']} rows, metrics={result['metrics']}")
    except Exception as e:
        logger.error(f"Retrain failed: {e}")
        _training_state.update(status="error", finished_at=datetime.now().isoformat(), error=str(e))


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Manage application lifecycle.

    This API reads Postgres tables owned by nem-ingestion and owns only
    ``forecast_history`` (created here). Startup is pool init + DDL.
    """
    global db

    # Skip initialization if database is already set (e.g., in tests)
    if db is not None:
        logger.info("Database already initialized (test mode), skipping lifespan startup")
        yield
        return

    # Startup
    db_url = os.getenv('DATABASE_URL')
    if not db_url:
        raise RuntimeError(
            "DATABASE_URL environment variable is required. "
            "Example: postgresql://postgres:localdev@localhost:5432/nem_dashboard"
        )
    db = NEMDatabase(db_url)
    await db.initialize()

    logger.info("nem-forward API started")

    yield

    # Shutdown
    if db:
        await db.close()

    logger.info("nem-forward API stopped")

app = FastAPI(
    title="nem-forward API",
    description="Price forecasting, BESS dispatch optimisation, and bid-band generation for the NEM",
    version="1.0.0",
    lifespan=lifespan
)

# Add CORS middleware
allowed_origins = os.getenv('ALLOWED_ORIGINS', 'http://localhost:3000,http://localhost:8050').split(',')
app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/")
async def root():
    """Root endpoint"""
    return {"message": "nem-forward API", "version": "1.0.0"}


@app.get("/health")
async def health():
    """Health check endpoint"""
    return {"status": "healthy", "database": "connected", "timestamp": datetime.now().isoformat()}


@app.get("/api/forecast/prices", response_model=PriceForecastResponse)
async def get_price_forecast(region: str):
    """7-day-ahead 30-min price forecast for a region, driven by latest PASA."""
    region = region.upper()
    if region not in REGIONS:
        raise HTTPException(
            status_code=400,
            detail=f"Unknown region '{region}'. Expected one of {REGIONS}.",
        )

    model = _get_forecaster()
    if model is None:
        raise HTTPException(
            status_code=503,
            detail="Price model not trained yet. Run: python -m scripts.train_forecaster",
        )

    try:
        data = await generate_forecast(db, region, model)
        return PriceForecastResponse(
            region=region,
            data=data,
            count=len(data),
            horizon_intervals=HORIZON_INTERVALS,
            model_trained_at=model.card.trained_at or None,
            message=f"{len(data)}-interval price forecast for {region}",
        )
    except Exception as e:
        logger.error(f"Error generating price forecast for {region}: {e}")
        raise HTTPException(status_code=500, detail=str(e))


def _sanitize_stats(stats):
    """NaN (the pure function's "no data yet" sentinel) -> None so the response is valid JSON."""
    return {k: (None if isinstance(v, float) and math.isnan(v) else v) for k, v in stats.items()}


@app.get("/api/forecast/accuracy", response_model=ForecastAccuracyResponse)
async def get_forecast_accuracy(
    region: str,
    days: int = Query(default=30, ge=1, le=365, description="Lookback window in days"),
):
    """Live accuracy of served forecasts vs realised prices, per lead-time bucket.

    Reads ``forecast_history`` joined to realised prices; n=0 buckets (not an
    error) before any forecasts have settled.
    """
    region = region.upper()
    if region not in REGIONS:
        raise HTTPException(
            status_code=400,
            detail=f"Unknown region '{region}'. Expected one of {REGIONS}.",
        )

    try:
        result = await load_forecast_accuracy(db, region, days=days)
        return ForecastAccuracyResponse(
            region=region,
            days=days,
            buckets=[_sanitize_stats(b) for b in result["buckets"]],
            overall=_sanitize_stats(result["overall"]),
            message=f"{result['overall']['n']}-row live accuracy for {region} over {days}d",
        )
    except Exception as e:
        logger.error(f"Error computing forecast accuracy for {region}: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/forecast/retrain")
async def retrain_forecast(
    days: int = Query(default=365, description="Training window length in days"),
    background_tasks: BackgroundTasks = None,
):
    """Kick off a model retrain (background); poll /api/forecast/status for progress."""
    if _training_state["status"] == "running":
        raise HTTPException(status_code=409, detail="A retrain is already in progress.")
    background_tasks.add_task(_run_retrain, days)
    return {"message": f"Retraining started on the last {days} days."}


@app.get("/api/forecast/status")
async def forecast_status():
    """Current training status plus the live model's trained-at timestamp."""
    model = _get_forecaster()
    return {**_training_state, "model_trained_at": model.card.trained_at if model else None}


@app.get("/api/predispatch/prices")
async def get_predispatch_prices(
    region: str,
    source: Literal["pd7day", "predispatch"] = Query(
        default="pd7day",
        description="pd7day: AEMO PD7Day (~6-hourly, 7 days). "
        "predispatch: regular 30-min PREDISPATCH (to end of next trading day).",
    ),
):
    """Latest AEMO pre-dispatch price (RRP) forecast for a region, for overlay."""
    region = region.upper()
    if region not in REGIONS:
        raise HTTPException(status_code=400, detail=f"Unknown region '{region}'.")

    if source == "predispatch":
        rows = await db.get_latest_predispatch_is_price(region)
    else:
        rows = await db.get_latest_predispatch_price(region)

    def iso(v):
        return v.isoformat() if hasattr(v, "isoformat") else v

    data = [{"interval_datetime": iso(r["interval_datetime"]), "rrp": r["rrp"]} for r in rows]
    return {
        "region": region,
        "source": source,
        "data": data,
        "count": len(data),
        "run_datetime": iso(rows[0]["run_datetime"]) if rows else None,
        "message": f"Latest {source} price forecast for {region} ({len(data)} intervals)",
    }


@app.get("/api/optimise/dispatch")
async def optimise_dispatch_endpoint(
    region: str,
    power_mw: float = Query(default=100.0, gt=0, description="Battery max power (MW)"),
    energy_mwh: float = Query(default=200.0, gt=0, description="Battery capacity (MWh)"),
    eff_rt: float = Query(default=0.85, gt=0, le=1.0, description="Round-trip efficiency"),
    cycle_cost_per_mwh: float = Query(
        default=0.0, ge=0, description="Degradation cost per MWh discharged ($/MWh)"
    ),
    cyclic: bool = Query(default=True, description="Force end-of-horizon SOC == start"),
):
    """Optimise BESS dispatch against the model's 7-day forecast for `region`."""
    region = region.upper()
    if region not in REGIONS:
        raise HTTPException(status_code=400, detail=f"Unknown region '{region}'.")

    model = _get_forecaster()
    if model is None:
        raise HTTPException(
            status_code=503,
            detail="Price model not trained yet. Run: python -m scripts.train_forecaster",
        )

    try:
        prices = await forecast_price_series(db, region, model)
        if prices.empty:
            raise HTTPException(status_code=503, detail="No forward PASA inputs available.")

        cfg = DispatchInputs(
            power_mw=power_mw,
            energy_mwh=energy_mwh,
            eff_rt=eff_rt,
            cycle_cost_per_mwh=cycle_cost_per_mwh,
            cyclic=cyclic,
        )
        result = optimise_dispatch(prices, cfg)

        schedule = [
            {
                "interval_datetime": row.interval_datetime.isoformat()
                if hasattr(row.interval_datetime, "isoformat")
                else str(row.interval_datetime),
                "charge_mw": round(float(row.charge_mw), 3),
                "discharge_mw": round(float(row.discharge_mw), 3),
                "soc_mwh": round(float(row.soc_mwh), 3),
                "net_mw": round(float(row.net_mw), 3),
                "price": round(float(row.price), 2),
                "revenue": round(float(row.revenue), 2),
            }
            for row in result.schedule.itertuples(index=False)
        ]
        return {
            "region": region,
            "inputs": {
                "power_mw": power_mw,
                "energy_mwh": energy_mwh,
                "duration_h": energy_mwh / power_mw if power_mw else None,
                "eff_rt": eff_rt,
                "cycle_cost_per_mwh": cycle_cost_per_mwh,
                "cyclic": cyclic,
            },
            "total_revenue": round(result.total_revenue, 2),
            "n_cycles": round(result.n_cycles, 3),
            "solver_status": result.solver_status,
            "schedule": schedule,
            "count": len(schedule),
            "message": f"Optimal dispatch for {region}: ${result.total_revenue:,.0f} over {len(schedule)} intervals",
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error optimising dispatch for {region}: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/bid-bands")
async def bid_bands_endpoint(
    region: str,
    power_mw: float = Query(default=100.0, gt=0),
    energy_mwh: float = Query(default=200.0, gt=0),
    eff_rt: float = Query(default=0.85, gt=0, le=1.0),
    cycle_cost_per_mwh: float = Query(default=0.0, ge=0),
    cyclic: bool = Query(default=True),
    day_offset: int = Query(
        default=0, ge=0, le=6,
        description="Which day of the 7-day forecast to compute bands for (0 = first day)",
    ),
    grid_mode: str = Query(
        default="kinks",
        description="'kinks' = derive grid from regional bid merit-order density (recommended); 'static' = use a hardcoded NEM-flavoured grid",
    ),
    lookback_days: int = Query(
        default=7, ge=1, le=30,
        description="Window of recent bids to inform the kink grid (ignored if grid_mode='static')",
    ),
):
    """Compute parametric bid bands for one day of the forecast.

    Sweeps the AEMO-flavoured 10-band price grid at each of the 48 30-min
    intervals in the chosen day; the LP sees the full 7-day forecast for
    intertemporal correctness. Each curve is returned both as the raw
    cumulative response (`grid`) and as bid-stack `tranches` (BANDAVAIL MW
    per band) on the discharge (offer) and charge (load) sides.
    """
    region = region.upper()
    if region not in REGIONS:
        raise HTTPException(status_code=400, detail=f"Unknown region '{region}'.")
    model = _get_forecaster()
    if model is None:
        raise HTTPException(status_code=503, detail="Price model not trained yet.")

    try:
        prices = await forecast_price_series(db, region, model)
        if prices.empty:
            raise HTTPException(status_code=503, detail="No forward PASA inputs available.")

        start_offset = day_offset * 48  # 48 × 30-min intervals per day
        if start_offset >= len(prices):
            raise HTTPException(
                status_code=400,
                detail=f"day_offset {day_offset} is beyond the {len(prices)}-interval forecast.",
            )

        cfg = DispatchInputs(
            power_mw=power_mw,
            energy_mwh=energy_mwh,
            eff_rt=eff_rt,
            cycle_cost_per_mwh=cycle_cost_per_mwh,
            cyclic=cyclic,
        )

        if grid_mode == "kinks":
            grid = await derived_grid(db, region, lookback_days)
            if len(grid) < 2:  # fallback if no bids returned
                grid = list(DEFAULT_PRICE_GRID)
            else:
                # Bid kinks alone miss the charge side (generators rarely bid
                # where BESS charge thresholds live); union in forecast kinks.
                grid = sorted(set(grid) | set(forecast_kink_grid(prices)))
        else:
            grid = list(DEFAULT_PRICE_GRID)

        result = await asyncio.to_thread(
            compute_bid_curves, prices, cfg, 48, grid, start_offset
        )

        curves = [
            {
                "interval_datetime": c.interval_datetime.isoformat()
                if hasattr(c.interval_datetime, "isoformat")
                else str(c.interval_datetime),
                "forecast_price": round(c.forecast_price, 2),
                "grid": [
                    {
                        "price": round(p, 2),
                        "discharge_mw": round(d, 3),
                        "charge_mw": round(ch, 3),
                    }
                    for (p, d, ch) in c.grid
                ],
                "discharge_tranches": [round(t, 3) for t in c.discharge_tranches()],
                "charge_tranches": [round(t, 3) for t in c.charge_tranches()],
            }
            for c in result.curves
        ]
        return {
            "region": region,
            "inputs": {
                "power_mw": power_mw,
                "energy_mwh": energy_mwh,
                "duration_h": energy_mwh / power_mw if power_mw else None,
                "eff_rt": eff_rt,
                "cycle_cost_per_mwh": cycle_cost_per_mwh,
                "cyclic": cyclic,
            },
            "day_offset": day_offset,
            "grid_mode": grid_mode,
            "lookback_days": lookback_days if grid_mode == "kinks" else None,
            "horizon_intervals": result.horizon_intervals,
            "price_grid": result.price_grid,
            "n_lp_solves": result.n_lp_solves,
            "curves": curves,
            "message": (
                f"Bid bands for {region} day {day_offset}"
                f" (grid={grid_mode}): "
                f"{result.horizon_intervals} intervals × "
                f"{len(result.price_grid)} bands = {result.n_lp_solves} LP solves"
            ),
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error computing bid bands for {region}: {e}")
        raise HTTPException(status_code=500, detail=str(e))


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("app.main:app", host="0.0.0.0", port=8000, reload=True)
