"""
AI-Driven Battery Load and Thermal Stress Monitoring and Correction System
Dashboard Server - Real-time Data Aggregation and API Gateway

This service provides:
- Real-time battery telemetry from edge devices (voltage, current, temperature)
- AI/ML predictions for thermal stress classification
- Corrective action recommendations and control signals
- Web-based monitoring dashboard with multi-tab analytics
- RESTful APIs for data access and analysis

Architecture:
  Edge Device (MilkV) -> MongoDB <- Dashboard Server -> Web Dashboard
"""

import os
import logging
from flask import Flask, jsonify, render_template
from pymongo import MongoClient
from pymongo.errors import PyMongoError
from dotenv import load_dotenv

load_dotenv(override=True)

MONGO_URI = os.getenv("MONGO_URI", "mongodb://localhost:27017/")
DATABASE_NAME = os.getenv("DATABASE_NAME", "ev_battery_monitoring")
RAW_COLLECTION = os.getenv("RAW_COLLECTION", "edge_raw")
PREDICT_COLLECTION = os.getenv("PREDICT_COLLECTION", "edge_predict")
CORRECTION_COLLECTION = os.getenv("CORRECTION_COLLECTION", "edge_correction")
PORT = int(os.getenv("PORT", "5050"))
RAW_TIMELINE_LIMIT = int(os.getenv("RAW_TIMELINE_LIMIT", "30"))
PREDICT_TIMELINE_LIMIT = int(os.getenv("PREDICT_TIMELINE_LIMIT", "30"))

RAW_TIME_FIELD = "ingested_at_utc"
PREDICT_TIME_FIELD = "predicted_at_utc"

app = Flask(__name__)
logging.basicConfig(level=os.getenv("LOG_LEVEL", "INFO").upper(), format="%(asctime)s %(levelname)s %(message)s")
logger = logging.getLogger("dashboard_server")

client = MongoClient(MONGO_URI, serverSelectionTimeoutMS=5000)
db = client[DATABASE_NAME]
raw_collection = db[RAW_COLLECTION]
predict_collection = db[PREDICT_COLLECTION]
correction_collection = db[CORRECTION_COLLECTION]


def _safe_int(value: str | None, default: int) -> int:
    try:
        return int(value) if value is not None else default
    except ValueError:
        return default


def _ensure_indexes() -> None:
    raw_collection.create_index(RAW_TIME_FIELD)
    predict_collection.create_index(PREDICT_TIME_FIELD)
    correction_collection.create_index(PREDICT_TIME_FIELD)


def _error_response(message: str, status: int = 500):
    return jsonify({"success": False, "error": message}), status


def _serialize_id(doc: dict | None):
    if doc and "_id" in doc:
        doc["_id"] = str(doc["_id"])
    return doc


def _db_is_connected() -> bool:
    try:
        client.admin.command("ping")
        return True
    except Exception:
        return False


@app.route("/")
def home():
    return render_template("index.html")


@app.route("/api/raw/latest")
def raw_latest():
    try:
        doc = raw_collection.find_one(sort=[(RAW_TIME_FIELD, -1)])
        if not doc:
            return jsonify({"success": True, "data": None, "message": "No records yet"})
        return jsonify({"success": True, "data": _serialize_id(doc)})
    except PyMongoError as exc:
        logger.exception("Failed to fetch latest raw record")
        return _error_response(f"Database query failed: {exc}")


@app.route("/api/raw/timeline")
def raw_timeline():
    limit = _safe_int(os.getenv("RAW_TIMELINE_LIMIT"), RAW_TIMELINE_LIMIT)
    try:
        rows = list(raw_collection.find().sort(RAW_TIME_FIELD, -1).limit(limit))
        rows = [_serialize_id(row) for row in rows]
        return jsonify({"success": True, "count": len(rows), "data": rows})
    except PyMongoError as exc:
        logger.exception("Failed to fetch raw timeline")
        return _error_response(f"Database query failed: {exc}")


@app.route("/api/predict/latest")
def predict_latest():
    try:
        doc = predict_collection.find_one(sort=[(PREDICT_TIME_FIELD, -1)])
        if not doc:
            return jsonify({"success": True, "data": None, "message": "No predictions yet"})
        return jsonify({"success": True, "data": _serialize_id(doc)})
    except PyMongoError as exc:
        logger.exception("Failed to fetch latest prediction")
        return _error_response(f"Database query failed: {exc}")


@app.route("/api/latest")
def latest_legacy_alias():
    # Backward compatibility for older dashboard clients.
    return predict_latest()


@app.route("/api/predict/timeline")
def predict_timeline():
    limit = _safe_int(os.getenv("PREDICT_TIMELINE_LIMIT"), PREDICT_TIMELINE_LIMIT)
    try:
        rows = list(predict_collection.find().sort(PREDICT_TIME_FIELD, -1).limit(limit))
        rows = [_serialize_id(row) for row in rows]
        return jsonify({"success": True, "count": len(rows), "data": rows})
    except PyMongoError as exc:
        logger.exception("Failed to fetch prediction timeline")
        return _error_response(f"Database query failed: {exc}")


@app.route("/api/timeline")
def timeline_legacy_alias():
    # Backward compatibility for older dashboard clients.
    return predict_timeline()


@app.route("/api/correction/latest")
def correction_latest():
    try:
        doc = correction_collection.find_one(sort=[(PREDICT_TIME_FIELD, -1)])
        if not doc:
            return jsonify({"success": True, "data": None, "message": "No corrections yet"})
        return jsonify({"success": True, "data": _serialize_id(doc)})
    except PyMongoError as exc:
        logger.exception("Failed to fetch latest correction")
        return _error_response(f"Database query failed: {exc}")


@app.route("/api/correction/timeline")
def correction_timeline():
    limit = _safe_int(os.getenv("PREDICT_TIMELINE_LIMIT"), PREDICT_TIMELINE_LIMIT)
    try:
        rows = list(correction_collection.find().sort(PREDICT_TIME_FIELD, -1).limit(limit))
        rows = [_serialize_id(row) for row in rows]
        return jsonify({"success": True, "count": len(rows), "data": rows})
    except PyMongoError as exc:
        logger.exception("Failed to fetch correction timeline")
        return _error_response(f"Database query failed: {exc}")


@app.route("/api/status")
def status():
    db_status = "connected" if _db_is_connected() else "disconnected"

    return jsonify(
        {
            "success": True,
            "service": "dashboard_server",
            "database": db_status,
            "collections": {
                "raw": RAW_COLLECTION,
                "predict": PREDICT_COLLECTION,
                "correction": CORRECTION_COLLECTION,
            },
        }
    )


@app.route("/healthz")
def healthz():
    return jsonify({"success": True, "service": "dashboard_server", "status": "ok"})


@app.route("/readyz")
def readyz():
    if _db_is_connected():
        return jsonify({"success": True, "service": "dashboard_server", "ready": True})
    return jsonify({"success": False, "service": "dashboard_server", "ready": False}), 503


_ensure_indexes()
logger.info("Dashboard server configured | db=%s raw=%s predict=%s", DATABASE_NAME, RAW_COLLECTION, PREDICT_COLLECTION)


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=PORT, debug=False)
