# Edge Intelligence Module - AI-Driven Battery Monitoring System

On-device ML inference and real-time thermal stress prediction on MilkV edge device.

## Purpose

Autonomous edge intelligence for battery thermal management:
- **Sensor Data Integration**: Real-time ingestion from STM32 via serial gateway
- **Adaptive Filtering**: Kalman and RLS estimators for noisy sensor streams
- **AI-Driven Inference**: TinyML Random Forest models for thermal risk classification
- **Corrective Actions**: Autonomous recommendations (cooling, load reduction, emergency shutdown)
- **MongoDB Persistence**: Stream predictions and control actions to cloud

## Architecture

```
STM32 Sensors (Serial) → [Filters] → [Feature Extraction] → [TinyML Models] → [MongoDB + Actions]
                         Kalman/RLS    Thermal Indicators    RFC Classifier    Persistent Output
```

## Key Modules

| Module | Purpose |
|--------|---------|
| `app.py` | Worker loop coordinating sensor reads and inference pipeline |
| `pipeline.py` | Core ML inference stages (filter → feature → model → action) |
| `models.py` | Data structures for sensor and prediction records |
| `config.py` | MongoDB, TinyML model, and thermal parameter settings |
| `train.py` | Offline training of Random Forest thermal stress classifier |
| `filters/kalman.py` | Adaptive Kalman filtering for multi-sensor fusion |
| `filters/rls.py` | Recursive Least Squares for online voltage estimation |
| `storage/mongo_writer.py` | MongoDB persistence and collection management |
| `tinyml/inference.py` | Quantized TinyML model execution (edge-optimized) |
| `transport/serial_reader.py` | STM32 serial packet parsing and deserialization |

## Data Flow

1. **Raw Data**: `edge_raw` collection (voltage, current, temperature, humidity)
2. **Filtering**: Adaptive estimation with confidence bounds
3. **Inference**: TinyML models predict thermal risk (Low/Medium/High/Critical)
4. **Action**: Recommend corrective action (cooling PWM, load reduction, emergency trip)
5. **Output**: Store predictions in `edge_predict` collection

## Setup

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
```

## Run

Continuous worker (monitors sensor stream and streams predictions):

```powershell
python app.py
```

Single-pass worker (process one batch, then exit):

```powershell
python app.py --once
```

Legacy STDIN mode (for testing):

```powershell
python app.py --source stdin
```

In this mode, each input line must be one JSON object with raw packet fields.

## Environment Variables

Defined in `.env.example`:

- `MONGO_URI`: MongoDB connection string
- `DATABASE_NAME`: database name
- `RAW_COLLECTION`: source collection for raw telemetry
- `PREDICT_COLLECTION`: destination collection for predictions
- `MILKV_ID`: node identifier written to prediction metadata
- `MODEL_PATH`: model file path relative to this folder or absolute path
- `WORKER_SLEEP_SEC`: polling delay when no new raw data exists
- `WORKER_BATCH_SIZE`: max raw records processed per loop

## Raw Input Contract

Worker expects `raw_data` values nested inside each raw row:

```json
{
	"sensor_id": "battery_001",
	"sequence_id": 123,
	"timestamp_utc": "2026-03-19T10:15:30Z",
	"raw_data": {
		"temperature_c": 36.4,
		"voltage_v": 351.8,
		"current_a": 22.1,
		"humidity_pct": 50.0,
		"soc_pct": 76.0,
		"ambient_temp_c": 28.9,
		"battery_location": "pack_a1"
	},
	"ingested_at_utc": "2026-03-19T10:15:30Z",
	"processed": false
}
```

## Prediction Output Shape

Example fields written to `edge_predict`:

- `raw_ref_id`
- `sensor_id`, `sequence_id`, `timestamp_utc`, `predicted_at_utc`
- `filtered_data`
- `estimation`
- `ml_output`
- `control_action`
- `edge_meta`

## Model Training

Train and write artifacts locally:

```powershell
python train.py
```

Defaults:

- Dataset: `EV_Battery_Charging_5000_Extended.csv`
- Output directory: `tinyml/`

Override options:

```powershell
python train.py --csv .\EV_Battery_Charging_5000_Extended.csv --output-dir .\tinyml
```

## Runtime Behavior and Idempotency

- `raw_ref_id` is indexed as unique in prediction collection.
- Reprocessing the same raw document updates existing prediction instead of duplicating.
- Worker handles transient MongoDB read errors and retries after sleep.

## Operational Tips

- Keep `MODEL_PATH=tinyml/model.pkl` unless you intentionally move artifacts.
- Use `python app.py --once` in CI smoke tests.
- If no predictions appear, verify raw rows have `processed != true`.
