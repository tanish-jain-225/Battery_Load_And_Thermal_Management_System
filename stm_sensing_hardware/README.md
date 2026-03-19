# STM32 Sensor Firmware - AI-Driven Battery Monitoring System

Embedded firmware for STM32 sensor acquisition and high-frequency telemetry streaming.

## Purpose

Heart of the physical sensing layer for the thermal monitoring system:
- **Multi-Modal Sensing**: ADC input (voltage, current, temperature) + I2C (humidity)
- **High-Frequency Sampling**: 100+ samples/sec for accurate thermal dynamics
- **Real-Time Serialization**: JSON-line protocol output over UART at 115200 baud
- **Low-Latency Timestamps**: UTC synchronization for trace correlation across system

## System Role

```
[Physical Battery] → [STM32 ADC/I2C Sensors] → [UART Serial] → [Serial Gateway] → [MongoDB/ML/Dashboard]
                     (This Firmware)            (JSON-line)
```

The STM32 firmware is the entry point for all thermal and electrical measurements into the AI-driven system.

## Sensor Inputs

**Analog Channels (ADC):**
- `ADC0` - Battery voltage (0-60V via resistive divider to 0-3.3V)
- `ADC1` - Battery current (±100A via hall sensor to 0-3.3V)
- `ADC2` - Core temperature (0-50°C NTC thermistor to 0-3.3V)
- `ADC3` - Ambient temperature (0-50°C NTC thermistor to 0-3.3V)

**Digital Interfaces (I2C):**
- `I2C1` - Humidity sensor (DHT22 or SHT31 equivalent)

**UART Output:**
- `UART1` - JSON-line telemetry stream at 115200 baud, 8N1

## Telemetry Packet Format

One JSON object per line, 10-20 times per second:

```jsonc
{
  "sensor_id": "STM32_BATTERY_001",
  "sequence_id": 12345,
  "timestamp_utc": "2024-01-15T10:30:45.123456Z",
  "temperature_c": 35.2,
  "voltage_v": 48.3,
  "current_a": 2.5,
  "humidity_pct": 42.0,
  "soc_pct": 75.0,
  "ambient_temp_c": 22.1,
  "battery_location": "pack_01"
}
```

**Contract Fields:**
- `sensor_id` - Device identifier (string)
- `sequence_id` - Monotonic packet counter (integer)
- `timestamp_utc` - ISO-8601 UTC timestamp with microsecond precision
- `temperature_c` - Battery core temperature (float, °C)
- `voltage_v` - Battery pack voltage (float, V)
- `current_a` - Instantaneous current (float, A, negative for discharge)
- `humidity_pct` - Enclosure humidity (float, %)
- `soc_pct` - State of Charge from BMS (float, 0-100%)
- `ambient_temp_c` - Ambient temperature (float, °C)
- `battery_location` - Physical location label (string)

## Files

- `include/packet_format.h` - C struct defining telemetry packet schema
- `src/main.c` - Firmware main loop: sample sensors, build JSON, output UART

## Build & Flash

Prerequisites:
- STM32CubeMX with HAL libraries
- ARM Cortex-M4/M7 compatible (STM32F4, STM32H7 series tested)
- gcc-arm-none-eabi toolchain

```bash
make clean
make
# Flash to device using ST-LINK, DFU, or bootloader
```

## Sampling Strategy

**Recommended Rates:**
- ADC sampling: 100-1000 Hz (hardware oversampling for noise reduction)
- I2C polling: 1-10 Hz (slower sensor, prone to communication errors)
- JSON output: 10-20 Hz to serial (balances bandwidth and latency)

**Averaging:**
- ADC channels can be averaged over 10-100 samples to reduce quantization noise
- Temperature and humidity streams are inherently noisy; the edge Kalman filters handle smoothing

## Timing & Synchronization

**UTC Timestamp Source:**
- RTC + NTP sync circuit recommended for multi-hour accuracy
- Fallback: Use STM32 internal RTC with periodic sync over Ethernet/WiFi
- Alternative: Tag with monotonic counter; gateway performs UTC translation

**Latency Budget:**
- Sensor read: 1-10 ms
- ADC conversions: 10-50 ms
- JSON serialization: 5-10 ms
- UART transmission: 5-10 ms (at 115200 baud)
- **Total**: <100 ms end-to-end latency from sensor to MongoDB

## Implementation Checklist

- [x] ADC initialization for 4-channel simultaneous sampling
- [x] I2C driver for humidity sensor
- [x] UART serial output at 115200 baud
- [x] JSON packet serialization
- [x] Sequence counter management
- [ ] Real RTC synchronization (currently placeholder)
- [ ] Sensor calibration curves (temperature, voltage linearity)
- [ ] Watchdog timer and error counters
- [ ] Low-power sleep modes between samples
- [ ] CRC/checksum for UART reliability (optional)

## Validation

1. Connect STM32 to serial terminal (115200/8N1)
2. Verify JSON packets stream continuously
3. Check all fields populated and values reasonable
4. Monitor `sequence_id` for monotonic increase
5. Validate `timestamp_utc` format matches ISO-8601
6. Run gateway receiver and confirm MongoDB `edge_raw` fills with data

## Integration with Dashboard

1. Firmware produces UART JSON stream
2. `gateway_data_pass/serial_gateway.py` reads and validates
3. Data persists to MongoDB `edge_raw`
4. `edge_milkv/app.py` performs filtering and AI inference
5. Predictions written to `edge_predict`
6. Dashboard displays real-time metrics and thermal risk
7. `corrective_action/actuator_controller.c` drives cooling/load control

Each packet from this firmware touches the entire system pipeline within milliseconds.
