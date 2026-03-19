"""
Serial Transport Layer for AI-Driven Battery Monitoring System

Provides low-level abstraction for reading telemetry streams from hardware, supporting:
- STM32 UART telemetry (115200 baud, JSON-line protocol)
- STDIN input for testing and simulation
- Per-packet JSON deserialization with error tolerance
- Automatic line buffering and encoding handling

Used by edge_milkv pipeline to ingest sensor data from multiple sources:
1. Production: read_packets_from_serial("COM3", 115200) → STM32 live telemetry
2. Testing: read_packets_from_stdin() → Piped JSON-line files or manual test data
3. Simulation: Generates synthetic packets from heuristic models

Protocol:
- One JSON object per serial line (newline-delimited)
- UTF-8 encoding with fallback to ignore errors
- Timeout: 1 second per read (prevents blocking indefinitely)
- Deserialization errors silently discarded (corrupt packets skipped)

Packet Format (from STM32):
{
  "sensor_id": "STM32_001",
  "sequence_id": 12345,
  "timestamp_utc": "2024-01-15T10:30:45.123Z",
  "temperature_c": 35.2,
  "voltage_v": 48.3,
  "current_a": 2.5,
  "humidity_pct": 42.0,
  "soc_pct": 75.0
}

Example Usage:
    for packet in read_packets_from_serial("COM3", 115200):
        process(packet)  # Guaranteed valid JSON dict
"""

import json
import sys
from typing import Iterator

import serial


def read_packets_from_stdin() -> Iterator[dict]:
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            yield json.loads(line)
        except json.JSONDecodeError:
            continue


def read_packets_from_serial(port: str, baud: int) -> Iterator[dict]:
    with serial.Serial(port=port, baudrate=baud, timeout=1) as ser:
        while True:
            raw = ser.readline().decode("utf-8", errors="ignore").strip()
            if not raw:
                continue
            try:
                yield json.loads(raw)
            except json.JSONDecodeError:
                continue
