CREATE EXTENSION IF NOT EXISTS timescaledb;

-- Step 1: normal table
CREATE TABLE IF NOT EXISTS telemetry (
    ts          TIMESTAMPTZ NOT NULL,
    device_id   TEXT        NOT NULL,
    field       TEXT        NOT NULL,
    value_num   DOUBLE PRECISION NOT NULL,
    raw_topic   TEXT        NOT NULL,
    payload     JSONB       NOT NULL,
    ingested_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- Step 2: convert to hypertable
SELECT create_hypertable('telemetry', 'ts', if_not_exists => TRUE);

-- Step 3: index
CREATE INDEX IF NOT EXISTS idx_telemetry_device_field_ts
ON telemetry (device_id, field, ts DESC);