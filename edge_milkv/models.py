"""
Data Models for AI-Driven Battery Monitoring System
Defines packet structures for sensor data, predictions, and control actions
"""

from dataclasses import dataclass
from typing import Any, Dict


@dataclass
class RawPacket:
    sensor_id: str
    sequence_id: int
    timestamp_utc: str
    temperature_c: float
    voltage_v: float
    current_a: float
    humidity_pct: float
    soc_pct: float
    ambient_temp_c: float | None = None
    battery_location: str | None = None

    @staticmethod
    def from_dict(payload: Dict[str, Any]) -> "RawPacket":
        required = [
            "sensor_id",
            "sequence_id",
            "timestamp_utc",
            "temperature_c",
            "voltage_v",
            "current_a",
            "humidity_pct",
            "soc_pct",
        ]
        missing = [k for k in required if k not in payload]
        if missing:
            raise ValueError(f"Missing fields: {missing}")

        return RawPacket(
            sensor_id=str(payload["sensor_id"]),
            sequence_id=int(payload["sequence_id"]),
            timestamp_utc=str(payload["timestamp_utc"]),
            temperature_c=float(payload["temperature_c"]),
            voltage_v=float(payload["voltage_v"]),
            current_a=float(payload["current_a"]),
            humidity_pct=float(payload["humidity_pct"]),
            soc_pct=float(payload["soc_pct"]),
            ambient_temp_c=float(payload["ambient_temp_c"]) if payload.get("ambient_temp_c") is not None else None,
            battery_location=payload.get("battery_location"),
        )
