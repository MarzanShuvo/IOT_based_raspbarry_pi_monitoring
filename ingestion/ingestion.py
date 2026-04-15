import json
import os
import signal
import sys
from datetime import datetime

import paho.mqtt.client as mqtt
import psycopg
import redis
from dotenv import load_dotenv

load_dotenv()

MQTT_BROKER = os.getenv("MQTT_BROKER", "127.0.0.1")
MQTT_PORT = int(os.getenv("MQTT_PORT", "1883"))
MQTT_TOPIC = os.getenv("MQTT_TOPIC", "pico/#")

PGHOST = os.getenv("PGHOST", "127.0.0.1")
PGPORT = int(os.getenv("PGPORT", "5432"))
PGDATABASE = os.getenv("PGDATABASE", "raspberry_pi_iot")
PGUSER = os.getenv("PGUSER", "postgres")
PGPASSWORD = os.getenv("PGPASSWORD", "postgres")

REDIS_HOST = os.getenv("REDIS_HOST", "127.0.0.1")
REDIS_PORT = int(os.getenv("REDIS_PORT", "6379"))
REDIS_DB = int(os.getenv("REDIS_DB", "0"))

DEVICE_ID = os.getenv("DEVICE_ID", "pico2w")
DEVICE_TZ_OFFSET = os.getenv("DEVICE_TZ_OFFSET", "+06:00")

TOPIC_MAP = {
    "temperature": "temp",
    "random": "rnd",
    "toggle_state": "toggle",
}


def parse_device_timestamp(payload: dict) -> datetime:
    date_str = payload["date"]
    time_str = payload["time"]
    iso_str = f"{date_str}T{time_str}{DEVICE_TZ_OFFSET}"
    return datetime.fromisoformat(iso_str)


class IngestionService:
    def __init__(self) -> None:
        self.pg = psycopg.connect(
            host=PGHOST,
            port=PGPORT,
            dbname=PGDATABASE,
            user=PGUSER,
            password=PGPASSWORD,
            autocommit=True,
        )
        self.redis = redis.Redis(
            host=REDIS_HOST,
            port=REDIS_PORT,
            db=REDIS_DB,
            decode_responses=True,
        )

        self.mqtt = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
        self.mqtt.on_connect = self.on_connect
        self.mqtt.on_message = self.on_message
        self.mqtt.on_disconnect = self.on_disconnect

    def close(self) -> None:
        try:
            self.mqtt.disconnect()
        except Exception:
            pass
        try:
            self.pg.close()
        except Exception:
            pass

    def insert_telemetry(
        self,
        ts: datetime,
        device_id: str,
        field: str,
        value_num: float,
        raw_topic: str,
        payload: dict,
    ) -> None:
        query = """
        INSERT INTO telemetry (ts, device_id, field, value_num, raw_topic, payload)
        VALUES (%s, %s, %s, %s, %s, %s::jsonb)
        """
        with self.pg.cursor() as cur:
            cur.execute(
                query,
                (
                    ts,
                    device_id,
                    field,
                    value_num,
                    raw_topic,
                    json.dumps(payload),
                ),
            )

    def update_latest_state(
        self,
        ts: datetime,
        device_id: str,
        field: str,
        value_num: float,
    ) -> None:
        key = f"latest:{device_id}:{field}"
        value = {
            "ts": ts.isoformat(),
            "device_id": device_id,
            "field": field,
            "value": value_num,
        }
        self.redis.set(key, json.dumps(value))

    def handle_payload(self, raw_topic: str, payload_bytes: bytes) -> None:
        payload_text = payload_bytes.decode("utf-8").strip()

        if not payload_text.startswith("{"):
            print(f"Skipping invalid payload: {payload_text}")
            return

        payload = json.loads(payload_text)

        topic_leaf = raw_topic.split("/")[-1]
        if topic_leaf not in TOPIC_MAP:
            print(f"Skipping unknown topic: {raw_topic}")
            return

        if not all(k in payload for k in ("date", "time", "value")):
            print(f"Skipping malformed payload: {payload_text}")
            return

        field = TOPIC_MAP[topic_leaf]
        ts = parse_device_timestamp(payload)
        value_num = float(payload["value"])

        self.insert_telemetry(
            ts=ts,
            device_id=DEVICE_ID,
            field=field,
            value_num=value_num,
            raw_topic=raw_topic,
            payload=payload,
        )
        self.update_latest_state(
            ts=ts,
            device_id=DEVICE_ID,
            field=field,
            value_num=value_num,
        )

        print(f"Saved -> {field} | {ts.isoformat()} | {value_num}")

    def on_connect(self, client, userdata, flags, reason_code, properties=None) -> None:
        print(f"Connected to MQTT: {reason_code}")
        client.subscribe(MQTT_TOPIC)
        print(f"Subscribed to: {MQTT_TOPIC}")

    def on_disconnect(self, client, userdata, disconnect_flags, reason_code, properties=None) -> None:
        print(f"Disconnected from MQTT: {reason_code}")

    def on_message(self, client, userdata, msg) -> None:
        try:
            self.handle_payload(msg.topic, msg.payload)
        except Exception as exc:
            print(f"Error processing {msg.topic}: {exc}")

    def run(self) -> None:
        self.mqtt.connect(MQTT_BROKER, MQTT_PORT, keepalive=60)
        self.mqtt.loop_forever()


def main() -> int:
    service = IngestionService()

    def shutdown(signum, frame):
        print("Shutting down...")
        service.close()
        sys.exit(0)

    signal.signal(signal.SIGINT, shutdown)
    signal.signal(signal.SIGTERM, shutdown)

    try:
        service.run()
    finally:
        service.close()

    return 0


if __name__ == "__main__":
    raise SystemExit(main())