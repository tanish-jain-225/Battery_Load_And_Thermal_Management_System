# Serial Gateway - AI-Driven Battery Monitoring System

Bridge between STM32 hardware sensors and MongoDB cloud storage for real-time thermal monitoring.

## Purpose

Enables continuous sensor data acquisition and cloud persistence:
- **STM32 Serial Interface**: JSON-line packet stream parsing from embedded sensors
- **Real-time Ingestion**: Immediate storage to MongoDB `edge_raw` collection
- **Resilience**: Fallback data generation if hardware/serial communication fails
- **Data Integrity**: Validation and schema enforcement for all sensor packets

## Role In System

```
STM32 Sensors → [Serial Gateway] → [MongoDB edge_raw] → [Edge Intelligence] → [Web Dashboard]
                (validation)         (persistence)       (ML inference)       (visualization)
```

The gateway is the critical bridge ensuring uninterrupted data flow from physical sensors to AI-driven analytics.

## Data Integrity

1. **Receive**: JSON-line packets from STM32 over serial (115200 baud)
2. **Validate**: Verify structure, field types, and sensor value ranges
3. **Persist**: Insert valid packets into MongoDB `edge_raw` collection
4. **Fallback**: Generate synthetic sensor data if hardware fails (ensures analytics continuity)

## Setup

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
```

## Run

Continuous gateway mode (monitors serial indefinitely):

```powershell
python serial_gateway.py
```

Finite smoke test (process 1 packet, then exit):

```powershell
python serial_gateway.py --count 1
```

Custom serial settings:

```powershell
python serial_gateway.py --port COM5 --baudrate 115200
```

## CLI Arguments

- `--port`: Override serial port (e.g., `COM5`, `/dev/ttyUSB0`)
- `--baudrate`: Override baud rate (default: 115200)
- `--count`: Number of successful ingestions before exit (`0` = continuous)

## STM32 Input Contract

Expected one JSON object per serial line with fields:

**Required:**
- `sensor_id` - Device identifier
- `sequence_id` - Packet counter
- `timestamp_utc` - UTC timestamp (ISO-8601)
- `temperature_c` - Battery core temperature (°C)
- `voltage_v` - Battery voltage (V)
- `current_a` - Charge/discharge current (A)
- `humidity_pct` - Enclosure humidity (%)
- `soc_pct` - State of Charge (%)

**Optional:**
- `ambient_temp_c` - Ambient temperature (°C)
- `battery_location` - Physical location label

## MongoDB Raw Document Format

```jsonc
{
  "sensor_id": "STM32_001",
  "sequence_id": 12345,
  "timestamp_utc": "2024-01-15T10:30:45.123Z",
  "raw_data": {
    "voltage_v": 48.3,
    "current_a": 2.5,
    "temperature_c": 35.2,
    "humidity_pct": 42.0,
    "soc_pct": 75.0,
    "ambient_temp_c": 22.1
  },
  "ingested_at_utc": "2024-01-15T10:30:46.001Z",
  "processed": false
}
```

## Failure Handling

- **Serial unavailable**: Insert fallback synthetic payload
- **Empty serial line**: Insert fallback payload
- **Invalid JSON**: Insert fallback payload
- **Out-of-range values**: Clamp to configured min/max bounds

This resilience ensures MongoDB `edge_raw` continues receiving data even during hardware transients or sensor firmware glitches.

## Environment Variables

**MongoDB:**
- `MONGO_URI` - Connection string
- `DATABASE_NAME` - Database name
- `RAW_COLLECTION` - Collection name (default: `edge_raw`)

**Serial Port:**
- `SERIAL_PORT` - Device path
- `SERIAL_BAUDRATE` - Speed (default: 115200)
- `SERIAL_TIMEOUT_SEC` - Read timeout
- `SERIAL_FALLBACK_ENABLED` - Enable synthetic fallback
- `SERIAL_FALLBACK_INTERVAL_SEC` - Fallback injection interval

**Sensor Calibration:**
- `STM_SENSOR_ID` - Device identifier
- `STM_BATTERY_LOCATION` - Physical location label
- `STM_START_SEQ` - Starting sequence number
- `STM_TEMP_MIN/MAX` - Temperature range (°C)
- `STM_VOLT_MIN/MAX` - Voltage range (V)
- `STM_CURR_MIN/MAX` - Current range (A)
- `STM_HUMID_MIN/MAX` - Humidity range (%)
- `STM_SOC_MIN/MAX` - SOC range (%)
- `STM_AMBIENT_MIN/MAX` - Ambient temp range (°C)
- Missing required fields -> fallback payload inserted.
- Type conversion failures -> fallback payload inserted.

## Troubleshooting

- No rows in `edge_raw`:
	- Check `MONGO_URI`, `DATABASE_NAME`, `RAW_COLLECTION`.
	- Ensure gateway process is running.
- Always fallback mode:
	- Verify serial port and baudrate match STM hardware output.