"""
Serial Gateway for STM32 Sensor Integration
Part of: AI-Driven Battery Load and Thermal Stress Monitoring System

Functionality:
- Reader serial packets from STM32 microcontroller
- Parse and validate sensor telemetry data
- Write to MongoDB for cloud sync
- Handles connection retry and error recovery
- Supports both live serial data and synthetic test data

Packet Format:
  Binary packets with voltage, current, temperature, humidity, SOC
  Deserialized to RawPacket model for MongoDB persistence
"""

import argparse
import json
import logging
import os
import random
import time
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from dotenv import load_dotenv
from pymongo import MongoClient
from pymongo.errors import DuplicateKeyError, OperationFailure, PyMongoError

try:
    import serial
    from serial import SerialException
except Exception:  # pragma: no cover
    serial = None

    class SerialException(Exception):
        pass


logging.basicConfig(level=os.getenv("LOG_LEVEL", "INFO").upper(), format="%(asctime)s %(levelname)s %(message)s")
logger = logging.getLogger("serial_gateway")


@dataclass
class GatewaySettings:
    mongo_uri: str
    database_name: str
    raw_collection: str
    sensor_id: str
    battery_location: str
    serial_port: str
    serial_baudrate: int
    serial_timeout_sec: float
    fallback_enabled: bool
    fallback_interval_sec: float
    start_seq: int
    temp_min: float
    temp_max: float
    volt_min: float
    volt_max: float
    curr_min: float
    curr_max: float
    humid_min: float
    humid_max: float
    soc_min: float
    soc_max: float
    ambient_min: float
    ambient_max: float


REQUIRED_FIELDS = {
    "sensor_id",
    "sequence_id",
    "timestamp_utc",
    "temperature_c",
    "voltage_v",
    "current_a",
    "humidity_pct",
    "soc_pct",
}


def _to_int(name: str, default: int) -> int:
    try:
        return int(os.getenv(name, str(default)))
    except ValueError:
        return default


def _to_float(name: str, default: float) -> float:
    try:
        return float(os.getenv(name, str(default)))
    except ValueError:
        return default


def _to_bool(name: str, default: bool) -> bool:
    val = os.getenv(name)
    if val is None:
        return default
    return val.strip().lower() in {"1", "true", "yes", "y", "on"}


def load_envs() -> None:
    # Priority 1: gateway_data_pass/.env
    load_dotenv(override=True)

    # Priority 2: edge_milkv/.env for shared runtime settings
    edge_env = Path(__file__).resolve().parents[1] / "edge_milkv" / ".env"
    if edge_env.exists():
        load_dotenv(edge_env, override=False)


def load_settings() -> GatewaySettings:
    return GatewaySettings(
        mongo_uri=os.getenv("MONGO_URI", "mongodb://localhost:27017/"),
        database_name=os.getenv("DATABASE_NAME", "ev_battery_monitoring"),
        raw_collection=os.getenv("RAW_COLLECTION", "edge_raw"),
        sensor_id=os.getenv("STM_SENSOR_ID", "battery_001"),
        battery_location=os.getenv("STM_BATTERY_LOCATION", "pack_a1"),
        serial_port=os.getenv("SERIAL_PORT", "COM3"),
        serial_baudrate=_to_int("SERIAL_BAUDRATE", 115200),
        serial_timeout_sec=_to_float("SERIAL_TIMEOUT_SEC", 1.0),
        fallback_enabled=_to_bool("SERIAL_FALLBACK_ENABLED", True),
        fallback_interval_sec=_to_float("SERIAL_FALLBACK_INTERVAL_SEC", 1.0),
        start_seq=_to_int("STM_START_SEQ", 0),
        temp_min=_to_float("STM_TEMP_MIN", 28.0),
        temp_max=_to_float("STM_TEMP_MAX", 55.0),
        volt_min=_to_float("STM_VOLT_MIN", 300.0),
        volt_max=_to_float("STM_VOLT_MAX", 420.0),
        curr_min=_to_float("STM_CURR_MIN", 5.0),
        curr_max=_to_float("STM_CURR_MAX", 180.0),
        humid_min=_to_float("STM_HUMID_MIN", 25.0),
        humid_max=_to_float("STM_HUMID_MAX", 80.0),
        soc_min=_to_float("STM_SOC_MIN", 10.0),
        soc_max=_to_float("STM_SOC_MAX", 100.0),
        ambient_min=_to_float("STM_AMBIENT_MIN", 20.0),
        ambient_max=_to_float("STM_AMBIENT_MAX", 35.0),
    )


def validate_settings(settings: GatewaySettings) -> None:
    if settings.serial_baudrate <= 0:
        raise ValueError("SERIAL_BAUDRATE must be > 0")
    if settings.serial_timeout_sec <= 0:
        raise ValueError("SERIAL_TIMEOUT_SEC must be > 0")
    if settings.fallback_interval_sec <= 0:
        raise ValueError("SERIAL_FALLBACK_INTERVAL_SEC must be > 0")


def now_utc_iso() -> str:
    return datetime.utcnow().isoformat() + "Z"


def random_payload(seq: int, settings: GatewaySettings) -> dict:
    return {
        "sensor_id": settings.sensor_id,
        "sequence_id": seq,
        "timestamp_utc": now_utc_iso(),
        "temperature_c": round(random.uniform(settings.temp_min, settings.temp_max), 3),
        "voltage_v": round(random.uniform(settings.volt_min, settings.volt_max), 3),
        "current_a": round(random.uniform(settings.curr_min, settings.curr_max), 3),
        "humidity_pct": round(random.uniform(settings.humid_min, settings.humid_max), 3),
        "soc_pct": round(random.uniform(settings.soc_min, settings.soc_max), 3),
        "ambient_temp_c": round(random.uniform(settings.ambient_min, settings.ambient_max), 3),
        "battery_location": settings.battery_location,
    }


def payload_to_raw_doc(payload: dict, settings: GatewaySettings) -> dict:
    return {
        "sensor_id": str(payload["sensor_id"]),
        "sequence_id": int(payload["sequence_id"]),
        "timestamp_utc": str(payload["timestamp_utc"]),
        "raw_data": {
            "temperature_c": float(payload["temperature_c"]),
            "voltage_v": float(payload["voltage_v"]),
            "current_a": float(payload["current_a"]),
            "humidity_pct": float(payload["humidity_pct"]),
            "soc_pct": float(payload["soc_pct"]),
            "ambient_temp_c": float(payload.get("ambient_temp_c")) if payload.get("ambient_temp_c") is not None else None,
            "battery_location": str(payload.get("battery_location") or settings.battery_location),
        },
        "ingested_at_utc": now_utc_iso(),
        "processed": False,
    }


def is_valid_payload(payload: dict) -> tuple[bool, str]:
    if not isinstance(payload, dict):
        return False, "payload is not an object"

    missing = [field for field in REQUIRED_FIELDS if field not in payload]
    if missing:
        return False, f"missing fields: {missing}"

    try:
        _ = str(payload["sensor_id"])
        _ = int(payload["sequence_id"])
        _ = str(payload["timestamp_utc"])
        _ = float(payload["temperature_c"])
        _ = float(payload["voltage_v"])
        _ = float(payload["current_a"])
        _ = float(payload["humidity_pct"])
        _ = float(payload["soc_pct"])
        if payload.get("ambient_temp_c") is not None:
            _ = float(payload.get("ambient_temp_c"))
    except (TypeError, ValueError) as exc:
        return False, f"type conversion failed: {exc}"

    return True, "ok"


def open_serial(settings: GatewaySettings):
    if serial is None:
        raise RuntimeError("pyserial is not installed. Install dependencies from requirements.txt")

    return serial.Serial(
        port=settings.serial_port,
        baudrate=settings.serial_baudrate,
        timeout=settings.serial_timeout_sec,
    )


def ensure_indexes(collection):
    collection.create_index("ingested_at_utc")
    try:
        collection.create_index([("sensor_id", 1), ("sequence_id", 1)], unique=True)
    except (DuplicateKeyError, OperationFailure):
        logger.warning(
            "Skipping unique index on (sensor_id, sequence_id): using existing compatible index configuration"
        )
        collection.create_index([("sensor_id", 1), ("sequence_id", 1)], unique=False)
    collection.create_index("processed")


def main() -> None:
    parser = argparse.ArgumentParser(description="Serial gateway: STM receiver to MongoDB with fallback")
    parser.add_argument("--port", type=str, default=None, help="Serial port override (example: COM3 or /dev/ttyUSB0)")
    parser.add_argument("--baudrate", type=int, default=None, help="Serial baudrate override")
    parser.add_argument("--count", type=int, default=0, help="Optional finite insert count; 0 means infinite")
    args = parser.parse_args()

    load_envs()
    settings = load_settings()
    validate_settings(settings)

    serial_port = args.port if args.port else settings.serial_port
    baudrate = args.baudrate if args.baudrate else settings.serial_baudrate

    client = MongoClient(settings.mongo_uri, serverSelectionTimeoutMS=5000)

    fallback_seq = settings.start_seq
    inserted = 0

    try:
        client.admin.command("ping")
        collection = client[settings.database_name][settings.raw_collection]
        ensure_indexes(collection)

        logger.info(
            "Gateway started | db=%s collection=%s serial=%s@%s fallback=%s",
            settings.database_name,
            settings.raw_collection,
            serial_port,
            baudrate,
            settings.fallback_enabled,
        )

        while True:
            used_fallback = False
            payload = None

            try:
                serial_settings = GatewaySettings(**{**settings.__dict__, "serial_port": serial_port, "serial_baudrate": baudrate})
                with open_serial(serial_settings) as ser:
                    line = ser.readline().decode("utf-8", errors="ignore").strip()

                if not line:
                    raise ValueError("empty serial line")

                decoded = json.loads(line)
                valid, reason = is_valid_payload(decoded)
                if not valid:
                    raise ValueError(reason)

                payload = decoded
            except (SerialException, ValueError, json.JSONDecodeError, RuntimeError) as exc:
                if not settings.fallback_enabled:
                    logger.error("Gateway drop (fallback disabled): %s", exc)
                    time.sleep(settings.fallback_interval_sec)
                    continue

                payload = random_payload(fallback_seq, settings)
                fallback_seq += 1
                used_fallback = True
                logger.warning("Gateway fallback generated packet: %s", exc)

            try:
                raw_doc = payload_to_raw_doc(payload, settings)
                result = collection.insert_one(raw_doc)
                inserted += 1
                logger.info(
                    "Raw inserted %s | source=%s\nPayload: %s",
                    result.inserted_id,
                    "fallback" if used_fallback else "serial",
                    json.dumps(raw_doc, indent=2, default=str)
                )
            except PyMongoError as exc:
                logger.exception("MongoDB insert failed: %s", exc)

            if args.count > 0 and inserted >= args.count:
                break

            if used_fallback:
                time.sleep(settings.fallback_interval_sec)

    except KeyboardInterrupt:
        logger.info("Gateway interrupted by user, shutting down")
    finally:
        client.close()


if __name__ == "__main__":
    main()
