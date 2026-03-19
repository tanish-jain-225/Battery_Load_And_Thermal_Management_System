# Dashboard Server - AI-Driven Battery Monitoring System

Web-based monitoring dashboard and API gateway for thermal stress monitoring and load analysis.

## Purpose

Provides real-time visualization and analysis of:
- **Raw Sensor Data**: Voltage, current, temperature, humidity from STM32
- **Thermal Predictions**: AI/ML risk classifications (Low/Medium/High/Critical)
- **Load Analysis**: Electrical metrics correlation and health assessment
- **Thermal Analysis**: Temperature trends and cooling system status
- **System Overview**: Unified view of all monitored metrics

## Features

- **5-Tab Dashboard**: Overview, Raw Data, Thermal Predictions, Thermal Analysis, Load Analysis
- **Real-time Sync**: 5-second auto-refresh from all MongoDB collections
- **Data Export**: CSV export with complete sensor and prediction timelines
- **Responsive Design**: Mobile-first dark theme with professional UI
- **RESTful APIs**: REST endpoints for raw data, predictions, and status

## Responsibilities

- Aggregate data from MongoDB (`edge_raw`, `edge_predict`)
- Serve responsive web UI for monitoring and analysis
- Display TinyML thermal risk predictions
- Recommend corrective control actions based on thermal stress
- Expose APIs for external integrations

## Setup

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
```

## Run

```powershell
python app.py
```

Open dashboard at: `http://localhost:5050`

## Environment Variables

- `MONGO_URI`: MongoDB connection string
- `DATABASE_NAME`: database name
- `RAW_COLLECTION`: raw data collection name
- `PREDICT_COLLECTION`: prediction collection name
- `PORT`: Flask port (default `5050`)
- `RAW_TIMELINE_LIMIT`: raw timeline API limit
- `PREDICT_TIMELINE_LIMIT`: prediction timeline API limit

## API Endpoints

- `GET /api/raw/latest`
	- Latest raw record by `ingested_at_utc`
- `GET /api/raw/timeline`
	- Recent raw records, descending by `ingested_at_utc`
- `GET /api/predict/latest`
	- Latest prediction by `predicted_at_utc`
- `GET /api/predict/timeline`
	- Recent predictions, descending by `predicted_at_utc`
- `GET /api/latest`
	- Legacy alias for `GET /api/predict/latest`
- `GET /api/timeline`
	- Legacy alias for `GET /api/predict/timeline`
- `GET /api/status`
	- Service and DB connection status
- `GET /healthz`
	- Liveness endpoint
- `GET /readyz`
	- Readiness endpoint (returns 503 if DB not reachable)

## Frontend Behavior

- Auto-refresh interval is controlled in `static/app.js` (`REFRESH_INTERVAL_MS`).
- Latest cards and timeline tables refresh independently.
- API fetch failures are logged in browser console and do not crash the page.

## Notes

- Dashboard creates indexes for timeline sort fields at startup.
- Object IDs are serialized to strings for JSON safety.
- Keep dashboard and worker pointed to the same MongoDB and collection names.

## Troubleshooting

- UI loads but no data:
	- Check `gateway_data_pass/serial_gateway.py` and worker are running.
	- Verify `.env` points to the same `DATABASE_NAME` and collection names used by other services.
- `/readyz` returns 503:
	- MongoDB is unreachable from dashboard process.
