"""
Unit tests for NEMDatabase.

Requires DATABASE_URL environment variable set to a disposable PostgreSQL
database for the fixture-backed tests (see tests/conftest.py — test_db
TRUNCATEs every table it seeds before each test). The forecast_history
insert tests mock the pool directly instead, since the assertions are
about *how* the pool is called, not what ends up in a real database.
"""
import pytest
import pandas as pd
from datetime import datetime
from unittest.mock import AsyncMock, MagicMock

from app.database import NEMDatabase
from tests import db_seed as seed


class TestPriceHistoryQuery:
    """Tests for get_price_history (used by forecaster.load_training_frame)."""

    @pytest.mark.asyncio
    async def test_get_price_history(self, test_db):
        price_df = pd.DataFrame([
            {
                'settlementdate': datetime(2025, 1, 15, 10, 0),
                'region': 'NSW',
                'price': 85.50,
                'totaldemand': 7500.0,
                'price_type': 'PUBLIC'
            },
            {
                'settlementdate': datetime(2025, 1, 15, 10, 30),
                'region': 'NSW',
                'price': 90.00,
                'totaldemand': 7600.0,
                'price_type': 'PUBLIC'
            },
        ])
        await seed.insert_price_data(test_db, price_df)

        start = datetime(2025, 1, 1)
        end = datetime(2025, 1, 31)
        result = await test_db.get_price_history(start, end, price_type='PUBLIC')

        assert len(result) == 2

    @pytest.mark.asyncio
    async def test_get_price_history_with_region_filter(self, test_db):
        price_df = pd.DataFrame([
            {
                'settlementdate': datetime(2025, 1, 15, 10, 0),
                'region': 'NSW',
                'price': 85.50,
                'totaldemand': 7500.0,
                'price_type': 'PUBLIC'
            },
            {
                'settlementdate': datetime(2025, 1, 15, 10, 0),
                'region': 'VIC',
                'price': 72.30,
                'totaldemand': 5200.0,
                'price_type': 'PUBLIC'
            },
        ])
        await seed.insert_price_data(test_db, price_df)

        start = datetime(2025, 1, 1)
        end = datetime(2025, 1, 31)
        result = await test_db.get_price_history(start, end, region='NSW', price_type='PUBLIC')

        assert len(result) == 1
        assert result.iloc[0]['region'] == 'NSW'

    @pytest.mark.asyncio
    async def test_get_price_history_empty(self, test_db):
        start = datetime(2025, 1, 1)
        end = datetime(2025, 1, 31)
        result = await test_db.get_price_history(start, end, price_type='PUBLIC')

        assert isinstance(result, pd.DataFrame)
        assert len(result) == 0


class TestPasaForwardQuery:
    """Tests for get_pasa_forward (used by forecaster.load_forecast_inputs)."""

    @pytest.mark.asyncio
    async def test_returns_freshest_run_per_interval(self, test_db):
        # Two runs cover the same interval; the later run must win.
        df1 = pd.DataFrame([{
            'run_datetime': datetime(2025, 1, 15, 9, 0),
            'interval_datetime': datetime(2025, 1, 15, 12, 0),
            'regionid': 'NSW1',
            'demand50': 7000.0,
        }])
        df2 = pd.DataFrame([{
            'run_datetime': datetime(2025, 1, 15, 10, 0),
            'interval_datetime': datetime(2025, 1, 15, 12, 0),
            'regionid': 'NSW1',
            'demand50': 7500.0,
        }])
        await seed.insert_pdpasa_data(test_db, df1)
        await seed.insert_pdpasa_data(test_db, df2)

        rows = await test_db.get_pasa_forward('pdpasa_data', 'NSW1', datetime(2025, 1, 15, 0, 0))

        assert len(rows) == 1
        assert rows[0]['demand50'] == 7500.0

    @pytest.mark.asyncio
    async def test_filters_by_region_and_since(self, test_db):
        df = pd.DataFrame([
            {
                'run_datetime': datetime(2025, 1, 15, 9, 0),
                'interval_datetime': datetime(2025, 1, 15, 12, 0),
                'regionid': 'NSW1',
                'demand50': 7000.0,
            },
            {
                'run_datetime': datetime(2025, 1, 15, 9, 0),
                'interval_datetime': datetime(2025, 1, 14, 12, 0),  # before `since`
                'regionid': 'NSW1',
                'demand50': 6000.0,
            },
            {
                'run_datetime': datetime(2025, 1, 15, 9, 0),
                'interval_datetime': datetime(2025, 1, 15, 12, 0),
                'regionid': 'VIC1',  # different region
                'demand50': 5000.0,
            },
        ])
        await seed.insert_stpasa_data(test_db, df)

        rows = await test_db.get_pasa_forward('stpasa_data', 'NSW1', datetime(2025, 1, 15, 0, 0))

        assert len(rows) == 1
        assert rows[0]['interval_datetime'] == datetime(2025, 1, 15, 12, 0)

    @pytest.mark.asyncio
    async def test_unknown_table_raises(self, test_db):
        with pytest.raises(ValueError):
            await test_db.get_pasa_forward('not_a_real_table', 'NSW1', datetime(2025, 1, 15))

    @pytest.mark.asyncio
    async def test_empty_when_no_data(self, test_db):
        rows = await test_db.get_pasa_forward('pdpasa_data', 'NOREGION', datetime(2025, 1, 15))
        assert rows == []


class TestLatestPredispatchPriceQuery:
    """Tests for get_latest_predispatch_price (used by forecaster.load_forecast_inputs
    and the /api/predispatch/prices endpoint)."""

    @pytest.mark.asyncio
    async def test_returns_latest_run_only(self, test_db):
        older = pd.DataFrame([{
            'run_datetime': datetime(2025, 1, 15, 6, 0),
            'interval_datetime': datetime(2025, 1, 15, 6, 30),
            'regionid': 'NSW1',
            'rrp': 60.0,
        }])
        newer = pd.DataFrame([
            {
                'run_datetime': datetime(2025, 1, 15, 12, 0),
                'interval_datetime': datetime(2025, 1, 15, 12, 30),
                'regionid': 'NSW1',
                'rrp': 95.0,
            },
            {
                'run_datetime': datetime(2025, 1, 15, 12, 0),
                'interval_datetime': datetime(2025, 1, 15, 13, 0),
                'regionid': 'NSW1',
                'rrp': 110.0,
            },
        ])
        await seed.insert_predispatch_price(test_db, older)
        await seed.insert_predispatch_price(test_db, newer)

        rows = await test_db.get_latest_predispatch_price('NSW1')

        assert len(rows) == 2
        assert all(r['run_datetime'] == datetime(2025, 1, 15, 12, 0) for r in rows)
        assert rows[0]['interval_datetime'] == datetime(2025, 1, 15, 12, 30)

    @pytest.mark.asyncio
    async def test_empty_when_no_data(self, test_db):
        rows = await test_db.get_latest_predispatch_price('NOREGION')
        assert rows == []

    @pytest.mark.asyncio
    async def test_pd7day_and_predispatch_tables_stay_separate(self, test_db):
        pd7day = pd.DataFrame([{
            'run_datetime': datetime(2026, 12, 4, 4, 0),
            'interval_datetime': datetime(2026, 12, 4, 18, 30),
            'regionid': 'NSW1',
            'rrp': 17000.0,
        }])
        current = pd.DataFrame([
            {'run_datetime': datetime(2026, 12, 4, 11, 0), 'interval_datetime': datetime(2026, 12, 4, 18, 30),
             'regionid': 'NSW1', 'rrp': 900.0},
            {'run_datetime': datetime(2026, 12, 4, 11, 30), 'interval_datetime': datetime(2026, 12, 4, 18, 30),
             'regionid': 'NSW1', 'rrp': 1306.0},
        ])
        await seed.insert_predispatch_price(test_db, pd7day)
        await seed.insert_predispatch_price(test_db, current, table='predispatch_is_price')

        pd7_rows = await test_db.get_latest_predispatch_price('NSW1')
        is_rows = await test_db.get_latest_predispatch_is_price('NSW1')

        assert [r['rrp'] for r in pd7_rows] == [pytest.approx(17000.0)]
        assert [r['rrp'] for r in is_rows] == [pytest.approx(1306.0)]
        assert is_rows[0]['run_datetime'] == datetime(2026, 12, 4, 11, 30)


class TestForecastHistoryInsert:
    """Tests for insert_forecast_history method.

    Mocked at the pool level (rather than the live ``test_db`` fixture used
    elsewhere in this file) since the assertions here are about *how* the
    pool is called, not what ends up in a real database.
    """

    @pytest.mark.asyncio
    async def test_insert_forecast_history_empty_rows(self):
        """Empty input returns 0 without acquiring a connection."""
        db = NEMDatabase("postgresql://unused")
        db._pool = MagicMock()

        count = await db.insert_forecast_history([])

        assert count == 0
        db._pool.acquire.assert_not_called()

    @pytest.mark.asyncio
    async def test_insert_forecast_history(self):
        """Non-empty input calls executemany once with one 7-tuple per row."""
        mock_conn = AsyncMock()
        mock_pool = MagicMock()
        mock_pool.acquire.return_value.__aenter__.return_value = mock_conn
        mock_pool.acquire.return_value.__aexit__.return_value = None

        db = NEMDatabase("postgresql://unused")
        db._pool = mock_pool

        run_at = datetime(2026, 7, 9, 10, 0)
        interval_dt = datetime(2026, 7, 9, 10, 30)
        rows = [{
            "run_at": run_at, "interval_datetime": interval_dt, "region": "NSW1",
            "p50": 85.5, "p10": 70.1, "p90": 110.9, "model_trained_at": "2026-07-01T00:00:00",
        }]

        count = await db.insert_forecast_history(rows)

        assert count == 1
        mock_conn.executemany.assert_called_once()
        _, records = mock_conn.executemany.call_args.args
        assert records == [(run_at, interval_dt, "NSW1", 85.5, 70.1, 110.9, "2026-07-01T00:00:00")]
        assert all(len(r) == 7 for r in records)


class TestInitializeCreatesForecastHistory:
    """Tests that initialize() creates the forecast_history table this repo owns."""

    @pytest.mark.asyncio
    async def test_forecast_history_table_exists_after_initialize(self, test_db):
        async with test_db._pool.acquire() as conn:
            exists = await conn.fetchval(
                "SELECT EXISTS (SELECT 1 FROM information_schema.tables "
                "WHERE table_name = 'forecast_history')"
            )
        assert exists is True
