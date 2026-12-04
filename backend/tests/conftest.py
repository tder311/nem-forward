"""
Shared pytest fixtures for nem-forward tests.

Requires a running PostgreSQL instance for the database-backed tests.
Set DATABASE_URL to your test database — NEVER a live/shared one: the
test_db fixture TRUNCATEs every table it seeds before each test.
"""
import pytest
import pytest_asyncio
from pathlib import Path
import sys
import os

# Add the backend directory to the path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

# Configure pytest-asyncio
pytest_plugins = ('pytest_asyncio',)

from app.database import NEMDatabase

SCHEMA_SQL = (Path(__file__).parent / 'schema.sql').read_text()

_TABLES_TO_TRUNCATE = (
    "price_data, pdpasa_data, stpasa_data, predispatch_price, predispatch_is_price, forecast_history"
)


@pytest_asyncio.fixture
async def test_db():
    """Create a database for testing.

    Requires DATABASE_URL environment variable pointing to a PostgreSQL database.
    Applies the tests-only schema mirror (see tests/schema.sql — nem-ingestion
    owns the real DDL for everything but forecast_history) and truncates every
    table before each test.
    """
    db_url = os.getenv('DATABASE_URL')

    if not db_url:
        pytest.skip("DATABASE_URL environment variable not set. Set it to run database tests.")

    db = NEMDatabase(db_url)
    await db.initialize()

    async with db._pool.acquire() as conn:
        await conn.execute(SCHEMA_SQL)
        await conn.execute(f"TRUNCATE {_TABLES_TO_TRUNCATE} RESTART IDENTITY CASCADE")

    yield db
    await db.close()
