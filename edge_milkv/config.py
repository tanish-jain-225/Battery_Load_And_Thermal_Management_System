"""
Configuration Module for Edge Intelligence System
Settings for MongoDB, TinyML models, and thermal prediction parameters
Part of: AI-Driven Battery Load and Thermal Stress Monitoring System
"""

import os
from dataclasses import dataclass
from dotenv import load_dotenv

load_dotenv(override=True)

BASE_DIR = os.path.dirname(os.path.abspath(__file__))


def _resolve_model_path(path: str) -> str:
    if os.path.isabs(path):
        return path
    return os.path.normpath(os.path.join(BASE_DIR, path))


@dataclass
class Settings:
    mongo_uri: str = os.getenv("MONGO_URI", "mongodb://localhost:27017/")
    database_name: str = os.getenv("DATABASE_NAME", "ev_battery_monitoring")
    raw_collection: str = os.getenv("RAW_COLLECTION", "edge_raw")
    predict_collection: str = os.getenv("PREDICT_COLLECTION", "edge_predict")
    correction_collection: str = os.getenv("CORRECTION_COLLECTION", "edge_correction")
    milkv_id: str = os.getenv("MILKV_ID", "milkv-node-01")
    model_path: str = _resolve_model_path(os.getenv("MODEL_PATH", "tinyml/model.pkl"))
    worker_sleep_sec: float = float(os.getenv("WORKER_SLEEP_SEC", "1"))
    worker_batch_size: int = int(os.getenv("WORKER_BATCH_SIZE", "50"))


def get_settings() -> Settings:
    return Settings()
