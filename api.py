import json
import os

import psycopg
import redis
import paho.mqtt.publish as publish
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware

load_dotenv()

# ----------------------------
# Environment
# ----------------------------
MQTT_BROKER = os.getenv("MQTT_BROKER", "192.168.0.103")
MQTT_PORT = int(os.getenv("MQTT_PORT", "1883"))

PGHOST = os.getenv("PGHOST", "127.0.0.1")
PGPORT = int(os.getenv("PGPORT", "5432"))
PGDATABASE = os.getenv("PGDATABASE", "raspberry_pi_iot")
PGUSER = os.getenv("PGUSER", "postgres")
PGPASSWORD = os.getenv("PGPASSWORD", "postgres")

REDIS_HOST = os.getenv("REDIS_HOST", "127.0.0.1")
REDIS_PORT = int(os.getenv("REDIS_PORT", "6379"))
REDIS_DB = int(os.getenv("REDIS_DB", "0"))

DEVICE_ID = os.getenv("DEVICE_ID", "pico2w")

ALLOWED_FIELDS = {"temp", "rnd", "toggle"}

# ----------------------------
# FastAPI app
# ----------------------------
app = FastAPI(title="Raspberry Pi IoT API", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ----------------------------
# Helpers
# ----------------------------
def get_pg_conn():
    return psycopg.connect(
        host=PGHOST,
        port=PGPORT,
        dbname=PGDATABASE,
        user=PGUSER,
        password=PGPASSWORD,
        autocommit=True,
    )


def get_redis():
    return redis.Redis(
        host=REDIS_HOST,
        port=REDIS_PORT,
        db=REDIS_DB,
        decode_responses=True,
    )


# ----------------------------
# Routes
# ----------------------------
@app.get("/health")
def health():
    try:
        r = get_redis()
        pg = get_pg_conn()

        redis_ok = r.ping()

        with pg.cursor() as cur:
            cur.execute("SELECT 1;")
            pg_ok = cur.fetchone()[0] == 1

        pg.close()

        return {
            "status": "ok",
            "redis": redis_ok,
            "postgres": pg_ok,
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/latest")
def get_latest_all(device_id: str = DEVICE_ID):
    try:
        r = get_redis()
        result = {}

        for field in ALLOWED_FIELDS:
            key = f"latest:{device_id}:{field}"
            value = r.get(key)
            result[field] = json.loads(value) if value else None

        return {
            "device_id": device_id,
            "latest": result,
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/latest/{field}")
def get_latest_field(field: str, device_id: str = DEVICE_ID):
    if field not in ALLOWED_FIELDS:
        raise HTTPException(status_code=400, detail="Invalid field")

    try:
        r = get_redis()
        key = f"latest:{device_id}:{field}"
        value = r.get(key)

        if not value:
            raise HTTPException(status_code=404, detail="No data found")

        return json.loads(value)
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/history/{field}")
def get_history(
    field: str,
    device_id: str = DEVICE_ID,
    limit: int = Query(default=100, ge=1, le=1000),
):
    if field not in ALLOWED_FIELDS:
        raise HTTPException(status_code=400, detail="Invalid field")

    try:
        pg = get_pg_conn()

        query = """
        SELECT ts, device_id, field, value_num, raw_topic, payload, ingested_at
        FROM telemetry
        WHERE device_id = %s AND field = %s
        ORDER BY ts DESC
        LIMIT %s
        """

        with pg.cursor() as cur:
            cur.execute(query, (device_id, field, limit))
            rows = cur.fetchall()

        pg.close()

        result = []
        for row in rows:
            result.append(
                {
                    "ts": row[0].isoformat(),
                    "device_id": row[1],
                    "field": row[2],
                    "value": row[3],
                    "raw_topic": row[4],
                    "payload": row[5],
                    "ingested_at": row[6].isoformat(),
                }
            )

        return {
            "device_id": device_id,
            "field": field,
            "count": len(result),
            "items": result,
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/publish/toggle")
def publish_toggle(data: dict):
    try:
        value = str(data.get("value"))

        if value not in ["0", "1"]:
            raise HTTPException(status_code=400, detail="Invalid value")

        publish.single(
            topic="pico/toggle",
            payload=value,
            hostname=MQTT_BROKER,
            port=MQTT_PORT,
        )

        return {
            "status": "sent",
            "topic": "pico/toggle",
            "value": value,
        }
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))