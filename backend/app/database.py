"""
PostgreSQL database layer for nem-forward.

Reads ingestion-owned tables (pdpasa_data, stpasa_data, predispatch_price,
predispatch_is_price, price_data) — nem-ingestion owns their schema and every write. This app
owns exactly one table, ``forecast_history`` (served-forecast persistence),
and creates its DDL here.

Configuration:
    DATABASE_URL=postgresql://user:pass@localhost:5432/nem_dashboard
"""

import pandas as pd
from datetime import datetime
import logging
from typing import Optional, List, Dict, Any
from dataclasses import dataclass

import asyncpg

logger = logging.getLogger(__name__)


@dataclass
class DatabaseConfig:
    """Database configuration settings."""
    url: str
    pool_min: int = 5
    pool_max: int = 20


class NEMDatabase:
    """PostgreSQL interface for nem-forward.

    Reads ingestion-owned tables (schema/writes owned by nem-ingestion).
    Owns the schema and writes only for ``forecast_history``.
    """

    def __init__(self, db_url: str, pool_min: int = 5, pool_max: int = 20):
        """Initialize database connection.

        Args:
            db_url: PostgreSQL connection URL (postgresql://user:pass@host:port/db)
            pool_min: Minimum pool connections
            pool_max: Maximum pool connections
        """
        self.config = DatabaseConfig(url=db_url, pool_min=pool_min, pool_max=pool_max)
        self._pool: Optional[asyncpg.Pool] = None
        logger.info("Initialized NEMDatabase for PostgreSQL")

    async def initialize(self):
        """Open the connection pool and ensure forecast_history exists (this repo's own table)."""
        self._pool = await asyncpg.create_pool(
            self.config.url,
            min_size=self.config.pool_min,
            max_size=self.config.pool_max
        )

        async with self._pool.acquire() as conn:
            # Served price-forecaster output, one row per serve x interval x region
            await conn.execute("""
                CREATE TABLE IF NOT EXISTS forecast_history (
                    id BIGSERIAL PRIMARY KEY,
                    run_at TIMESTAMP NOT NULL,
                    interval_datetime TIMESTAMP NOT NULL,
                    region TEXT NOT NULL,
                    p50 REAL NOT NULL,
                    p10 REAL,
                    p90 REAL,
                    model_trained_at TEXT,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    UNIQUE (run_at, interval_datetime, region)
                )
            """)
            await conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_forecast_history_region_interval "
                "ON forecast_history(region, interval_datetime)"
            )

        logger.info("PostgreSQL connection pool initialized")

    async def close(self):
        """Close database connection pool."""
        if self._pool:
            await self._pool.close()
            self._pool = None
            logger.info("PostgreSQL connection pool closed")

    # ---- Price queries (ingestion-owned price_data) ----

    async def get_price_history(self, start_date: datetime, end_date: datetime, region: Optional[str] = None, price_type: str = 'DISPATCH') -> pd.DataFrame:
        """Get price data for a date range."""
        async with self._pool.acquire() as conn:
            if region:
                rows = await conn.fetch("""
                    SELECT * FROM price_data
                    WHERE price_type = $1 AND region = $2 AND settlementdate BETWEEN $3 AND $4
                    ORDER BY settlementdate
                """, price_type, region, start_date, end_date)
            else:
                rows = await conn.fetch("""
                    SELECT * FROM price_data
                    WHERE price_type = $1 AND settlementdate BETWEEN $2 AND $3
                    ORDER BY settlementdate
                """, price_type, start_date, end_date)

        if not rows:
            return pd.DataFrame()

        df = pd.DataFrame([dict(row) for row in rows])
        df['settlementdate'] = pd.to_datetime(df['settlementdate'])
        return df

    # ---- PASA queries (ingestion-owned pdpasa_data / stpasa_data) ----

    async def get_pasa_forward(
        self, table: str, region: str, since: datetime
    ) -> List[Dict[str, Any]]:
        """Freshest available PASA forecast per interval >= ``since``.

        Unlike a single-newest-run lookup, this spans all stored runs, so
        near-term intervals stay covered even when the newest run is stale
        (e.g. the ingester was down).
        """
        if table not in ("pdpasa_data", "stpasa_data"):
            raise ValueError(f"unknown PASA table: {table}")
        async with self._pool.acquire() as conn:
            rows = await conn.fetch(f"""
                SELECT DISTINCT ON (interval_datetime) * FROM {table}
                WHERE regionid = $1 AND interval_datetime >= $2
                ORDER BY interval_datetime ASC, run_datetime DESC
            """, region, since)
        return [dict(row) for row in rows]

    # ---- Predispatch queries (ingestion-owned predispatch_price / predispatch_is_price) ----

    async def get_latest_predispatch_price(self, region: str) -> List[Dict[str, Any]]:
        """Get the latest PD7Day run's RRP forecast for a region."""
        return await self._latest_region_price_run("predispatch_price", region)

    async def get_latest_predispatch_is_price(self, region: str) -> List[Dict[str, Any]]:
        """Get the latest 30-min PREDISPATCH run's RRP forecast for a region."""
        return await self._latest_region_price_run("predispatch_is_price", region)

    async def _latest_region_price_run(self, table: str, region: str) -> List[Dict[str, Any]]:
        if table not in ("predispatch_price", "predispatch_is_price"):
            raise ValueError(f"unknown pre-dispatch price table: {table}")
        async with self._pool.acquire() as conn:
            rows = await conn.fetch(f"""
                SELECT * FROM {table}
                WHERE regionid = $1
                AND run_datetime = (SELECT MAX(run_datetime) FROM {table} WHERE regionid = $1)
                ORDER BY interval_datetime ASC
            """, region)
        return [dict(row) for row in rows]

    # ---- forecast_history (owned by this repo — the only insert path) ----

    async def insert_forecast_history(self, rows: List[Dict[str, Any]]) -> int:
        """Persist a served forecast so misses are diagnosable and models scorecardable."""
        if not rows:
            return 0
        async with self._pool.acquire() as conn:
            await conn.executemany("""
                INSERT INTO forecast_history
                    (run_at, interval_datetime, region, p50, p10, p90, model_trained_at)
                VALUES ($1, $2, $3, $4, $5, $6, $7)
                ON CONFLICT (run_at, interval_datetime, region) DO NOTHING
            """, [
                (r["run_at"], r["interval_datetime"], r["region"], r["p50"],
                 r["p10"], r["p90"], r["model_trained_at"])
                for r in rows
            ])
        return len(rows)
