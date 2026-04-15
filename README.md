# Raspberry Pi IoT

A complete end-to-end IoT system built with a Raspberry Pi Pico W, MQTT, FastAPI, TimescaleDB, Redis, and a React dashboard.

## System overview

This project does the following:

- The Pico connects to Wi-Fi and publishes:
  - temperature
  - random value
  - toggle state
- The Pico also subscribes to a toggle command topic and turns its onboard LED on or off.
- Mosquitto acts as the MQTT broker.
- A Python ingestion service subscribes to MQTT, parses the messages, stores full history in TimescaleDB, and stores the latest values in Redis.
- A FastAPI backend serves latest values and history, and can publish toggle commands back to the Pico.
- A React dashboard displays live values, charts, and control buttons.

## Data flow

```text
Pico W
  ↓
MQTT Broker (Mosquitto)
  ↓
Ingestion Service
  ├── TimescaleDB (history)
  └── Redis (latest values)
  ↓
FastAPI
  ↓
React Dashboard
```

## MQTT topics

### Published by Pico

- `pico/temperature`
- `pico/random`
- `pico/toggle_state`

### Consumed by Pico

- `pico/toggle`

### Example payload

```json
{"date":"2026-04-15","time":"17:17:36","value":35.94}
```

## Project structure

```text
raspberry-pi-iot/
├── ingestion/
│   ├── .env
│   ├── ingestion.py
│   ├── schema.sql
│   └── requirements.txt
├── dashboard/
│   ├── src/
│   │   └── App.jsx
│   ├── package.json
│   └── ...
├── api.py
└── README.md
```

## Prerequisites

Install these on Ubuntu:

- Python 3.10+
- Node.js and npm
- PostgreSQL 14+
- TimescaleDB extension
- Redis
- Mosquitto MQTT broker

## 1. Start Mosquitto

Install:

```bash
sudo apt update
sudo apt install mosquitto mosquitto-clients -y
```

Start and enable:

```bash
sudo systemctl start mosquitto
sudo systemctl enable mosquitto
```

Verify:

```bash
sudo systemctl status mosquitto
ss -ltn | grep 1883
```

If you want LAN access, configure Mosquitto to listen on the network.

Example config file:

```conf
listener 1883
allow_anonymous true
```

Then restart:

```bash
sudo systemctl restart mosquitto
```

## 2. Start Redis

Install:

```bash
sudo apt install redis-server -y
```

Start and enable:

```bash
sudo systemctl start redis-server
sudo systemctl enable redis-server
```

Verify:

```bash
sudo systemctl status redis-server
ss -ltn | grep 6379
```

## 3. Start PostgreSQL and prepare TimescaleDB

Install PostgreSQL if needed:

```bash
sudo apt install postgresql postgresql-contrib -y
```

Start and enable:

```bash
sudo systemctl start postgresql
sudo systemctl enable postgresql
```

Create the project database:

```bash
sudo -u postgres psql
```

Inside psql:

```sql
CREATE DATABASE raspberry_pi_iot;
ALTER USER postgres WITH PASSWORD 'postgres';
\q
```

### Enable TimescaleDB

Connect to the project database:

```bash
psql -h 127.0.0.1 -U postgres -d raspberry_pi_iot
```

Enable the extension:

```sql
CREATE EXTENSION IF NOT EXISTS timescaledb;
\q
```

## 4. Create the telemetry table

Put this in `ingestion/schema.sql`:

```sql
CREATE EXTENSION IF NOT EXISTS timescaledb;

CREATE TABLE IF NOT EXISTS telemetry (
    ts          TIMESTAMPTZ NOT NULL,
    device_id   TEXT        NOT NULL,
    field       TEXT        NOT NULL,
    value_num   DOUBLE PRECISION NOT NULL,
    raw_topic   TEXT        NOT NULL,
    payload     JSONB       NOT NULL,
    ingested_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

SELECT create_hypertable('telemetry', 'ts', if_not_exists => TRUE);

CREATE INDEX IF NOT EXISTS idx_telemetry_device_field_ts
ON telemetry (device_id, field, ts DESC);
```

Run it:

```bash
cd ingestion
psql -h 127.0.0.1 -U postgres -d raspberry_pi_iot -f schema.sql
```

Verify:

```bash
psql -h 127.0.0.1 -U postgres -d raspberry_pi_iot -c "\d telemetry"
```

## 5. Configure the ingestion service

Create `ingestion/.env`:

```env
MQTT_BROKER=192.168.0.103
MQTT_PORT=1883
MQTT_TOPIC=pico/#

PGHOST=127.0.0.1
PGPORT=5432
PGDATABASE=raspberry_pi_iot
PGUSER=postgres
PGPASSWORD=postgres

REDIS_HOST=127.0.0.1
REDIS_PORT=6379
REDIS_DB=0

DEVICE_ID=pico2w
DEVICE_TZ_OFFSET=+06:00
```

Create `ingestion/requirements.txt`:

```txt
paho-mqtt
psycopg[binary]
redis
python-dotenv
```

Install dependencies:

```bash
cd ingestion
pip install -r requirements.txt
```

Run the ingestion service:

```bash
python3 ingestion.py
```

### Verify ingestion

Check TimescaleDB:

```bash
psql -h 127.0.0.1 -U postgres -d raspberry_pi_iot
```

Then:

```sql
SELECT ts, device_id, field, value_num
FROM telemetry
ORDER BY ts DESC
LIMIT 10;
```

Check Redis:

```bash
redis-cli GET latest:pico2w:temp
redis-cli GET latest:pico2w:rnd
redis-cli GET latest:pico2w:toggle
```

## 6. Run the FastAPI backend

Install Python dependencies for the API if needed:

```bash
pip install fastapi uvicorn psycopg[binary] redis python-dotenv paho-mqtt
```

Run the API:

```bash
uvicorn api:app --host 0.0.0.0 --port 8000 --reload
```

### Useful endpoints

- `GET /health`
- `GET /latest`
- `GET /latest/temp`
- `GET /latest/rnd`
- `GET /latest/toggle`
- `GET /history/temp?limit=20`
- `GET /history/rnd?limit=20`
- `GET /history/toggle?limit=20`
- `POST /publish/toggle`

### Test the API

```bash
curl http://127.0.0.1:8000/health
curl http://127.0.0.1:8000/latest
curl "http://127.0.0.1:8000/history/temp?limit=3"
```

Toggle LED from API:

```bash
curl -X POST http://127.0.0.1:8000/publish/toggle \
-H "Content-Type: application/json" \
-d '{"value":1}'
```

## 7. Run the React dashboard

Create the dashboard using Vite:

```bash
npm create vite@latest dashboard
```

Choose:

```text
React
JavaScript
```

Install dependencies:

```bash
cd dashboard
npm install
npm install recharts
```

Replace `src/App.jsx` with your dashboard code.

Run the dashboard:

```bash
npm run dev
```

Open:

```text
http://localhost:5173
```

## 8. Run the Pico

Upload these files to the Pico:

- `main.py`
- `umqtt_simple.py`

Make sure `main.py` is saved on the Pico so it runs automatically after boot.

### What Pico does

- connects to Wi-Fi
- syncs time from NTP
- publishes temperature, random value, and toggle state
- listens to `pico/toggle`
- turns onboard LED on or off

## 9. Manual MQTT tests

Listen to all topics:

```bash
mosquitto_sub -h 192.168.0.103 -t pico/# -v
```

Turn LED on:

```bash
mosquitto_pub -h 192.168.0.103 -t pico/toggle -m "1"
```

Turn LED off:

```bash
mosquitto_pub -h 192.168.0.103 -t pico/toggle -m "0"
```

## Startup order

Run the system in this order:

1. Mosquitto
2. Redis
3. PostgreSQL
4. Ingestion service
5. FastAPI
6. React dashboard
7. Pico device

## Quick run checklist

### Backend services

```bash
sudo systemctl start mosquitto
sudo systemctl start redis-server
sudo systemctl start postgresql
```

### Ingestion

```bash
cd ingestion
python3 ingestion.py
```

### API

```bash
uvicorn api:app --host 0.0.0.0 --port 8000 --reload
```

### Dashboard

```bash
cd dashboard
npm run dev
```

### Pico

Power on or reboot the Pico.

## Troubleshooting

### FastAPI works but dashboard does not update

Check CORS in `api.py`.

Make sure these origins are allowed:

```python
"http://localhost:5173"
"http://127.0.0.1:5173"
```

### Ingestion fails with `relation "telemetry" does not exist`

Run:

```bash
psql -h 127.0.0.1 -U postgres -d raspberry_pi_iot -f schema.sql
```

### Redis has no values

Check if ingestion service is running and writing latest values.

```bash
redis-cli KEYS '*'
```

### Pico cannot sync time

Try setting:

```python
ntptime.host = "time.google.com"
```

### MQTT connection resets

Verify Mosquitto is listening on LAN:

```bash
ss -ltn | grep 1883
```

## Summary

This project gives you a complete IoT stack:

- Pico as device layer
- MQTT as communication layer
- TimescaleDB for historical time-series data
- Redis for real-time latest values
- FastAPI for backend API and control
- React dashboard for monitoring and control

It is a solid MVP architecture and can be extended later with:

- WebSockets for true real-time updates
- authentication
- multiple devices
- alerts
- cloud deployment


## Result

## System Architecture Diagram

<p align="center">
  <img src="https://github.com/MarzanShuvo/IOT_based_raspbarry_pi_monitoring/blob/main/image/IOT.png" width="700"/>
</p>

