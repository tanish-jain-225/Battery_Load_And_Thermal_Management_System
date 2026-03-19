"""
AI-Driven Battery Load and Thermal Stress Monitoring System
Edge Intelligence Module (MilkV Processor)

This module provides:
- Real-time thermal stress prediction using TinyML models
- Adaptive Kalman filtering for noisy sensor data
- Edge-based inference for low-latency predictions
- Corrective action recommendations based on thermal classification
- MongoDB integration for persistence and cloud sync

Processing Pipeline:
  Raw Sensor Data -> Filtering -> Feature Extraction -> TinyML Inference -> Output
"""

import argparse
import time
import logging
import json
import sys
from datetime import datetime
from pymongo.errors import PyMongoError

from config import get_settings
from pipeline import EdgePipeline
from storage.mongo_writer import MongoWriter


PROCESSED_FLAG_FIELD = "processed"
RAW_SORT_FIELD = "ingested_at_utc"
PREDICT_REF_FIELD = "raw_ref_id"

logging.basicConfig(level=getattr(logging, "INFO"), format="%(asctime)s %(levelname)s %(message)s")
logger = logging.getLogger("edge_milkv")


def run_stdin_stream() -> None:
    settings = get_settings()
    pipeline = EdgePipeline(milkv_id=settings.milkv_id, model_path=settings.model_path)
    logger.info("STDIN mode started | model=%s", settings.model_path)

    processed = 0
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue

        try:
            payload = json.loads(line)
            pred_doc = pipeline.process(payload)
            print(json.dumps(pred_doc), flush=True)
            processed += 1
        except Exception as exc:
            logger.exception("STDIN prediction failed: %s", exc)

    logger.info("STDIN mode ended | processed=%s", processed)


def run_predict_raw(once: bool = False):
    settings = get_settings()

    predict_writer = MongoWriter(
        mongo_uri=settings.mongo_uri,
        database_name=settings.database_name,
        collection_name=settings.predict_collection,
    )
    correction_writer = MongoWriter(
        mongo_uri=settings.mongo_uri,
        database_name=settings.database_name,
        collection_name=settings.correction_collection,
    )
    raw_collection = predict_writer.get_collection(settings.raw_collection)

    # Keep worker idempotent and efficient.
    predict_writer.collection.create_index(PREDICT_REF_FIELD, unique=True)
    predict_writer.collection.create_index("predicted_at_utc")
    correction_writer.collection.create_index(PREDICT_REF_FIELD, unique=True)
    correction_writer.collection.create_index("predicted_at_utc")
    raw_collection.create_index([(PROCESSED_FLAG_FIELD, 1), (RAW_SORT_FIELD, 1)])

    pipeline = EdgePipeline(milkv_id=settings.milkv_id, model_path=settings.model_path)
    logger.info(
        "Predict worker started | db=%s raw=%s -> predict=%s model=%s",
        settings.database_name,
        settings.raw_collection,
        settings.predict_collection,
        settings.model_path,
    )

    while True:
        try:
            raw_rows = list(
                raw_collection.find({PROCESSED_FLAG_FIELD: {"$ne": True}})
                .sort(RAW_SORT_FIELD, 1)
                .limit(settings.worker_batch_size)
            )
        except PyMongoError as exc:
            logger.exception("Failed reading raw queue: %s", exc)
            time.sleep(settings.worker_sleep_sec)
            continue

        if not raw_rows:
            if once:
                logger.info("Predict worker completed one pass (no pending raw records)")
                break
            time.sleep(settings.worker_sleep_sec)
            continue

        for row in raw_rows:
            try:
                pred_doc = pipeline.predict_from_raw_doc(row)
                
                control_action = pred_doc.pop("control_action", {})
                correction_doc = {
                    PREDICT_REF_FIELD: pred_doc[PREDICT_REF_FIELD],
                    "timestamp_utc": pred_doc.get("timestamp_utc"),
                    "sensor_id": pred_doc.get("sensor_id"),
                    "predicted_at_utc": pred_doc.get("predicted_at_utc"),
                }
                correction_doc.update(control_action)
                
                predict_writer.upsert_one({PREDICT_REF_FIELD: pred_doc[PREDICT_REF_FIELD]}, pred_doc)
                correction_writer.upsert_one({PREDICT_REF_FIELD: correction_doc[PREDICT_REF_FIELD]}, correction_doc)
                raw_collection.update_one(
                    {"_id": row["_id"]},
                    {
                        "$set": {
                            PROCESSED_FLAG_FIELD: True,
                            "processed_at_utc": datetime.utcnow().isoformat() + "Z",
                        }
                    },
                )
                logger.info(
                    "Upserted to %s:\n%s", 
                    settings.predict_collection, 
                    json.dumps(pred_doc, indent=2, default=str)
                )
                logger.info(
                    "Upserted to %s:\n%s", 
                    settings.correction_collection, 
                    json.dumps(correction_doc, indent=2, default=str)
                )
            except Exception as exc:
                logger.exception("Prediction failed for raw _id=%s: %s", row.get("_id"), exc)

        if once:
            logger.info("Predict worker completed one pass")
            break


def main():
    parser = argparse.ArgumentParser(description="Milk-V prediction worker")
    parser.add_argument(
        "--source",
        choices=["mongo", "stdin"],
        default="mongo",
        help="Data source mode: mongo queue worker or stdin stream",
    )
    parser.add_argument("--once", action="store_true", help="Only for predict-raw mode: process one pass and exit")
    args = parser.parse_args()

    logger.info("Starting Milk-V prediction worker | source=%s", args.source)
    try:
        if args.source == "stdin":
            run_stdin_stream()
        else:
            run_predict_raw(once=args.once)
    except KeyboardInterrupt:
        logger.info("Worker interrupted by user, shutting down")


if __name__ == "__main__":
    main()
