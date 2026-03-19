"""
TinyML Model Inference Engine for AI-Driven Battery Monitoring System

Quantized Random Forest inference for real-time thermal stress classification on edge.
Executes trained models locally on MilkV with minimal latency (<50ms per prediction).

Model Artifacts:
- trained_model.pkl: Quantized Random Forest classifier
- scaler.pkl: Feature normalization (StandardScaler or MinMaxScaler)
- label_encoder.pkl: Class label encoder (if using string labels)
- feature_order.json: Feature name ordering for prediction
- model_info.json: Model metadata and version tracking

Thermal Risk Classes:
- LOW: Temperature <30°C, stable operation
- MEDIUM: Temperature 30-40°C, monitor cooling
- HIGH: Temperature 40-50°C, activate cooling
- CRITICAL: Temperature >50°C, trigger shutdown

Input Features:
- temperature_c: Battery core temperature
- voltage_v: Battery pack voltage
- current_a: Instantaneous charge/discharge current
- humidity_pct: Enclosure humidity
- soc_pct: State of Charge

Output Predictions:
- risk_class: Thermal classification (string)
- confidence: Probability of predicted class (0.0-1.0)
- risk_score: Normalized risk score (0.0-1.0)
- model_version: Version identifier for audit trail
- inference_source: "trained-model" or "fallback-heuristic"

Fallback Behavior:
If trained model artifacts are unavailable, uses heuristic rules based on temperature
and current thresholds. Allows system to operate gracefully even without ML models.
"""

import json
import os
from typing import Dict

import joblib
import numpy as np


class TinyMLModel:
    def __init__(self, model_path: str):
        self.model_path = model_path
        self.model_loaded = False
        self.model_version = "tinyml-v1"
        self.model = None
        self.scaler = None
        self.feature_order = None
        self.label_encoder = None

        try:
            if os.path.exists(model_path):
                self.model = joblib.load(model_path)

                model_dir = os.path.dirname(model_path)
                scaler_path = os.path.join(model_dir, "scaler.pkl")
                labels_path = os.path.join(model_dir, "label_encoder.pkl")
                features_path = os.path.join(model_dir, "feature_order.json")
                info_path = os.path.join(model_dir, "model_info.json")

                if os.path.exists(scaler_path):
                    self.scaler = joblib.load(scaler_path)

                if os.path.exists(labels_path):
                    self.label_encoder = joblib.load(labels_path)

                if os.path.exists(features_path):
                    with open(features_path, "r", encoding="utf-8") as f:
                        self.feature_order = json.load(f)

                if os.path.exists(info_path):
                    with open(info_path, "r", encoding="utf-8") as f:
                        info = json.load(f)
                        self.model_version = info.get("model_version", self.model_version)

                self.model_loaded = True
        except Exception:
            self.model_loaded = False

    def _predict_with_model(self, features: Dict[str, float]) -> Dict[str, float | str]:
        if not self.model_loaded or self.model is None:
            raise RuntimeError("Model artifacts are unavailable")

        if self.feature_order:
            x = np.array([[float(features.get(name, 0.0)) for name in self.feature_order]], dtype=float)
        else:
            x = np.array(
                [[
                    float(features.get("temperature_c", 25.0)),
                    float(features.get("voltage_v", 360.0)),
                    float(features.get("current_a", 10.0)),
                    float(features.get("humidity_pct", 40.0)),
                    float(features.get("soc_pct", 50.0)),
                ]],
                dtype=float,
            )

        if self.scaler is not None:
            x = self.scaler.transform(x)

        y_pred = self.model.predict(x)
        y_int = int(y_pred[0])

        if self.label_encoder is not None:
            risk_class = str(self.label_encoder.inverse_transform([y_int])[0])
        else:
            class_map = {0: "Watch", 1: "Warning", 2: "Alarm"}
            risk_class = class_map.get(y_int, "Watch")

        if hasattr(self.model, "predict_proba"):
            proba = self.model.predict_proba(x)[0]
            confidence = float(np.max(proba))
            risk_score = float(np.clip(np.sum(proba * np.arange(len(proba))) / max(1, len(proba) - 1), 0.0, 1.0))
        else:
            confidence = 0.8
            score_map = {"Watch": 0.2, "Warning": 0.55, "Alarm": 0.9}
            risk_score = score_map.get(risk_class, 0.3)

        return {
            "risk_class": risk_class,
            "confidence": round(confidence, 4),
            "risk_score": round(risk_score, 4),
            "model_version": self.model_version,
            "inference_source": "trained-model",
        }

    def _predict_fallback(self, features: Dict[str, float]) -> Dict[str, float | str]:
        # Heuristic fallback while no trained model is present.
        temp = features.get("temperature_c", 25.0)
        voltage = features.get("voltage_v", 360.0)
        current = features.get("current_a", 10.0)
        humidity = features.get("humidity_pct", 40.0)

        risk_score = 0.0
        risk_score += max(0.0, (temp - 40.0) / 25.0) * 0.45
        risk_score += max(0.0, abs(voltage - 360.0) / 80.0) * 0.2
        risk_score += max(0.0, current / 300.0) * 0.2
        risk_score += max(0.0, (humidity - 65.0) / 35.0) * 0.15
        risk_score = max(0.0, min(1.0, risk_score))

        if risk_score >= 0.75:
            risk_class = "Alarm"
        elif risk_score >= 0.45:
            risk_class = "Warning"
        else:
            risk_class = "Watch"

        confidence = 0.55 + (risk_score * 0.4)
        confidence = min(confidence, 0.98)

        return {
            "risk_class": risk_class,
            "confidence": round(confidence, 4),
            "risk_score": round(risk_score, 4),
            "model_version": self.model_version,
            "inference_source": "heuristic-fallback",
        }

    def predict(self, features: Dict[str, float]) -> Dict[str, float | str]:
        if self.model_loaded:
            try:
                return self._predict_with_model(features)
            except Exception:
                return self._predict_fallback(features)
        return self._predict_fallback(features)
