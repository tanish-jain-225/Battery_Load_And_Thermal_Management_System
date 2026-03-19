# Corrective Action Controller - AI-Driven Battery Monitoring System

Autonomous actuator controller that executes thermal stress mitigation actions from AI-driven predictions.

## Purpose

Implements the final control stage in the thermal management loop:
- **Real-time Decisions**: Monitor MongoDB `edge_predict` for AI-generated control recommendations
- **Autonomous Actions**: Execute 3 tiered corrective actions based on thermal risk
- **Hardware Integration**: Drive cooling system, load reduction relays, emergency trip circuitry
- **Feedback Loop**: Complete the autonomous thermal correction system without human intervention

## System Integration

```
[STM32 Sensors] → [Serial Gateway] → [MongoDB edge_raw]
                                           ↓
[Edge Intelligence] → [MongoDB edge_predict] → [Corrective Action Controller] → [Physical Actuators]
(Thermal Predictions)  (AI Decisions)          (This Module)                    (Cooling, Load, Trip)
```

## Corrective Actions

The controller executes three tiered responses to thermal stress:

| Action | Thermal Risk | Response | Purpose |
|--------|--------------|----------|---------|
| **Normal** | Low | PWM 0%, No load shedding | Standard operation |
| **Mild Derate** | Medium | PWM 30-50%, Shed 10-20% load | Early cooling + light load reduction |
| **Aggressive Cooling & Derate** | High | PWM 80-100%, Shed 50-70% load | Emergency cooling + significant load reduction |
| **Critical Shutdown** | Critical | PWM 100%, Shed 100% load, Relay Trip | Emergency disconnect to prevent thermal runaway |

## Files

- `actuator_controller.c` - Main controller with MongoDB real-time monitoring and actuator drivers
- `Makefile` - Linux build configuration for libmongoc/libbson
- `.env.example` - Configuration template (MongoDB URI, hardware pins, PWM ranges)

## Prerequisites

Install MongoDB C driver on edge hardware (MilkV):

```bash
sudo apt-get install libmongoc-dev libbson-dev pkg-config
```

Verify `pkg-config` resolves:
- `libmongoc-1.0`
- `libbson-1.0`

## Build

```bash
make
```

Outputs: `./actuator_controller` executable

## Run

Create configuration from template and run:

```bash
cp .env.example .env
./actuator_controller
```

The controller continuously monitors `edge_predict` collection and applies actions as thermal predictions stream in.

## Hardware Integration

Replace GPIO/PWM stubs with actual hardware drivers:

**Cooling Fan Control:**
```c
set_cooling_fan_pwm(int pwm_percent)  // 0-100% PWM duty cycle on pin
```

**Load Reduction Relay:**
```c
set_load_derate(int reduction_percent)  // Shed percentage of connected loads
```

**Emergency Trip Relay:**
```c
set_relay_trip(bool trip)  // true = disconnect battery, false = normal
```

## Configuration

Environment variables in `.env`:

**MongoDB:**
- `MONGO_URI` - Connection string (e.g., `mongodb://localhost:27017`)
- `DATABASE_NAME` - Database name
- `PREDICT_COLLECTION` - Predictions collection (default: `edge_predict`)

**Hardware Control:**
- `COOLING_FAN_GPIO_PIN` - PWM pin for cooling fan
- `LOAD_RELAY_GPIO_PIN` - GPIO pin for load shedding relay
- `TRIP_RELAY_GPIO_PIN` - GPIO pin for emergency trip relay
- `PWM_FREQUENCY_HZ` - PWM frequency (typical: 1000-5000 Hz)
- `MAX_DERATE_PCT` - Maximum load reduction percentage (0-100)

**Polling:**
- `QUERY_INTERVAL_SEC` - MongoDB polling interval (default: 1 second)
- `ACTION_DEADTIME_SEC` - Minimum time between corrective actions (prevents rapid cycling)

## System Behavior

1. Poll MongoDB `edge_predict` every 1-5 seconds
2. Read latest prediction document with `control_action` field
3. Extract action type, PWM%, and derate%
4. Apply to hardware actuators with safety deadtime
5. Log all actions to MongoDB `corrective_actions` collection
6. Repeat indefinitely

Falls back to safe state (normal operation) if predictions become stale (>30 seconds old).

## Dependencies

- **libmongoc**: MongoDB C driver
- **libbson**: BSON serialization library
- **Standard C99**: gcc/clang with C99 support

The controller runs continuously on edge hardware alongside the main intelligence module.
