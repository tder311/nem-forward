-- pdpasa_data / stpasa_data / predispatch_price / price_data are test-only
-- mirrors of nem-ingestion's schema — keep in sync; forecast_history is
-- OWNED by this repo (this is its real DDL, matching app/database.py).

CREATE TABLE IF NOT EXISTS price_data (
    id BIGSERIAL PRIMARY KEY,
    settlementdate TIMESTAMP NOT NULL,
    region TEXT NOT NULL,
    price REAL,
    totaldemand REAL,
    price_type TEXT NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(settlementdate, region, price_type)
);

CREATE TABLE IF NOT EXISTS pdpasa_data (
    id BIGSERIAL PRIMARY KEY,
    run_datetime TIMESTAMP NOT NULL,
    interval_datetime TIMESTAMP NOT NULL,
    regionid TEXT NOT NULL,
    demand10 REAL,
    demand50 REAL,
    demand90 REAL,
    reservereq REAL,
    capacityreq REAL,
    aggregatecapacityavailable REAL,
    aggregatepasaavailability REAL,
    surplusreserve REAL,
    lorcondition INTEGER,
    calculatedlor1level REAL,
    calculatedlor2level REAL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(run_datetime, interval_datetime, regionid)
);

CREATE TABLE IF NOT EXISTS stpasa_data (
    id BIGSERIAL PRIMARY KEY,
    run_datetime TIMESTAMP NOT NULL,
    interval_datetime TIMESTAMP NOT NULL,
    regionid TEXT NOT NULL,
    demand10 REAL,
    demand50 REAL,
    demand90 REAL,
    reservereq REAL,
    capacityreq REAL,
    aggregatecapacityavailable REAL,
    aggregatepasaavailability REAL,
    surplusreserve REAL,
    lorcondition INTEGER,
    calculatedlor1level REAL,
    calculatedlor2level REAL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(run_datetime, interval_datetime, regionid)
);

-- PREDISPATCH region price forecast (RRP), one row per run x interval x region
CREATE TABLE IF NOT EXISTS predispatch_price (
    id BIGSERIAL PRIMARY KEY,
    run_datetime TIMESTAMP NOT NULL,
    interval_datetime TIMESTAMP NOT NULL,
    regionid TEXT NOT NULL,
    rrp REAL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(run_datetime, interval_datetime, regionid)
);

-- 30-min PREDISPATCH (PredispatchIS) RRP, one row per run x interval x region
CREATE TABLE IF NOT EXISTS predispatch_is_price (
    id BIGSERIAL PRIMARY KEY,
    run_datetime TIMESTAMP NOT NULL,
    interval_datetime TIMESTAMP NOT NULL,
    regionid TEXT NOT NULL,
    rrp REAL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(run_datetime, interval_datetime, regionid)
);

-- Served price-forecaster output, one row per serve x interval x region.
-- This repo owns this table's DDL/migrations from here on.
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
);

-- Indexes
CREATE INDEX IF NOT EXISTS idx_price_settlement ON price_data(settlementdate);
CREATE INDEX IF NOT EXISTS idx_price_region ON price_data(region);
CREATE INDEX IF NOT EXISTS idx_price_settlement_region ON price_data(settlementdate, region);
CREATE INDEX IF NOT EXISTS idx_price_region_settlement ON price_data(region, settlementdate);
CREATE INDEX IF NOT EXISTS idx_price_region_type_settlement ON price_data(region, price_type, settlementdate);

CREATE INDEX IF NOT EXISTS idx_pdpasa_run ON pdpasa_data(run_datetime);
CREATE INDEX IF NOT EXISTS idx_pdpasa_region ON pdpasa_data(regionid);
CREATE INDEX IF NOT EXISTS idx_pdpasa_region_run ON pdpasa_data(regionid, run_datetime);
CREATE INDEX IF NOT EXISTS idx_stpasa_run ON stpasa_data(run_datetime);
CREATE INDEX IF NOT EXISTS idx_stpasa_region ON stpasa_data(regionid);
CREATE INDEX IF NOT EXISTS idx_stpasa_region_run ON stpasa_data(regionid, run_datetime);
CREATE INDEX IF NOT EXISTS idx_predispatch_region ON predispatch_price(regionid);
CREATE INDEX IF NOT EXISTS idx_predispatch_region_run ON predispatch_price(regionid, run_datetime);

CREATE INDEX IF NOT EXISTS idx_forecast_history_region_interval ON forecast_history(region, interval_datetime);
