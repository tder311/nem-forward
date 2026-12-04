"""Test-only data seeding helpers.

nem-ingestion owns the schema and every write against these tables in
production; this module exists only so pytest fixtures can populate the
tests-only schema (see tests/schema.sql) with rows to read back. These
functions are standalone (never part of the shipped app.database.NEMDatabase)
so runtime code never imports write helpers for ingestion-owned tables.
"""

import pandas as pd
from typing import Any, Dict, List


async def insert_price_data(db, df: pd.DataFrame) -> int:
    """Insert price data from DataFrame."""
    if df.empty:
        return 0

    records = []
    for _, row in df.iterrows():
        records.append((
            row['settlementdate'].to_pydatetime() if hasattr(row['settlementdate'], 'to_pydatetime') else row['settlementdate'],
            row['region'],
            row['price'],
            row['totaldemand'],
            row['price_type']
        ))

    async with db._pool.acquire() as conn:
        await conn.executemany("""
            INSERT INTO price_data
            (settlementdate, region, price, totaldemand, price_type)
            VALUES ($1, $2, $3, $4, $5)
            ON CONFLICT (settlementdate, region, price_type) DO UPDATE SET
                price = EXCLUDED.price,
                totaldemand = EXCLUDED.totaldemand
        """, records)

    return len(records)


async def insert_pdpasa_data(db, df: pd.DataFrame) -> int:
    """Insert PDPASA data from DataFrame."""
    if df.empty:
        return 0

    records = []
    for _, row in df.iterrows():
        records.append((
            row['run_datetime'].to_pydatetime() if hasattr(row['run_datetime'], 'to_pydatetime') else row['run_datetime'],
            row['interval_datetime'].to_pydatetime() if hasattr(row['interval_datetime'], 'to_pydatetime') else row['interval_datetime'],
            row['regionid'],
            row.get('demand10'),
            row.get('demand50'),
            row.get('demand90'),
            row.get('reservereq'),
            row.get('capacityreq'),
            row.get('aggregatecapacityavailable'),
            row.get('aggregatepasaavailability'),
            row.get('surplusreserve'),
            row.get('lorcondition'),
            row.get('calculatedlor1level'),
            row.get('calculatedlor2level')
        ))

    async with db._pool.acquire() as conn:
        await conn.executemany("""
            INSERT INTO pdpasa_data
            (run_datetime, interval_datetime, regionid, demand10, demand50, demand90,
             reservereq, capacityreq, aggregatecapacityavailable, aggregatepasaavailability,
             surplusreserve, lorcondition, calculatedlor1level, calculatedlor2level)
            VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11, $12, $13, $14)
            ON CONFLICT (run_datetime, interval_datetime, regionid) DO UPDATE SET
                demand10 = EXCLUDED.demand10,
                demand50 = EXCLUDED.demand50,
                demand90 = EXCLUDED.demand90,
                reservereq = EXCLUDED.reservereq,
                capacityreq = EXCLUDED.capacityreq,
                aggregatecapacityavailable = EXCLUDED.aggregatecapacityavailable,
                aggregatepasaavailability = EXCLUDED.aggregatepasaavailability,
                surplusreserve = EXCLUDED.surplusreserve,
                lorcondition = EXCLUDED.lorcondition,
                calculatedlor1level = EXCLUDED.calculatedlor1level,
                calculatedlor2level = EXCLUDED.calculatedlor2level
        """, records)

    return len(records)


async def insert_stpasa_data(db, df: pd.DataFrame) -> int:
    """Insert STPASA data from DataFrame."""
    if df.empty:
        return 0

    records = []
    for _, row in df.iterrows():
        records.append((
            row['run_datetime'].to_pydatetime() if hasattr(row['run_datetime'], 'to_pydatetime') else row['run_datetime'],
            row['interval_datetime'].to_pydatetime() if hasattr(row['interval_datetime'], 'to_pydatetime') else row['interval_datetime'],
            row['regionid'],
            row.get('demand10'),
            row.get('demand50'),
            row.get('demand90'),
            row.get('reservereq'),
            row.get('capacityreq'),
            row.get('aggregatecapacityavailable'),
            row.get('aggregatepasaavailability'),
            row.get('surplusreserve'),
            row.get('lorcondition'),
            row.get('calculatedlor1level'),
            row.get('calculatedlor2level')
        ))

    async with db._pool.acquire() as conn:
        await conn.executemany("""
            INSERT INTO stpasa_data
            (run_datetime, interval_datetime, regionid, demand10, demand50, demand90,
             reservereq, capacityreq, aggregatecapacityavailable, aggregatepasaavailability,
             surplusreserve, lorcondition, calculatedlor1level, calculatedlor2level)
            VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11, $12, $13, $14)
            ON CONFLICT (run_datetime, interval_datetime, regionid) DO UPDATE SET
                demand10 = EXCLUDED.demand10,
                demand50 = EXCLUDED.demand50,
                demand90 = EXCLUDED.demand90,
                reservereq = EXCLUDED.reservereq,
                capacityreq = EXCLUDED.capacityreq,
                aggregatecapacityavailable = EXCLUDED.aggregatecapacityavailable,
                aggregatepasaavailability = EXCLUDED.aggregatepasaavailability,
                surplusreserve = EXCLUDED.surplusreserve,
                lorcondition = EXCLUDED.lorcondition,
                calculatedlor1level = EXCLUDED.calculatedlor1level,
                calculatedlor2level = EXCLUDED.calculatedlor2level
        """, records)

    return len(records)


async def insert_predispatch_price(db, df: pd.DataFrame, table: str = 'predispatch_price') -> int:
    """Insert pre-dispatch region price (RRP) forecast rows (PD7Day by default)."""
    if df.empty:
        return 0
    records = []
    for _, row in df.iterrows():
        run = row['run_datetime']
        interval = row['interval_datetime']
        records.append((
            run.to_pydatetime() if hasattr(run, 'to_pydatetime') else run,
            interval.to_pydatetime() if hasattr(interval, 'to_pydatetime') else interval,
            row['regionid'],
            row.get('rrp'),
        ))

    async with db._pool.acquire() as conn:
        await conn.executemany(f"""
            INSERT INTO {table} (run_datetime, interval_datetime, regionid, rrp)
            VALUES ($1, $2, $3, $4)
            ON CONFLICT (run_datetime, interval_datetime, regionid) DO UPDATE SET
                rrp = EXCLUDED.rrp
        """, records)
    return len(records)
