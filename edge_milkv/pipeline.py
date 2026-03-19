"""
Edge Processing Pipeline for Thermal Stress Prediction
Part of: AI-Driven Battery Load and Thermal Stress Monitoring System

Pipeline Stages:
1. Sensor Data Input: Raw voltage, current, temperature readings
2. Filtering: Kalman filter + RLS adaptive filtering for noise reduction
3. Feature Engineering: Load estimation, thermal gradient computation
4. AI Inference: TinyML model execution for thermal risk classification
5. Control Output: Recommended corrective actions (PWM, load reduction, relay)

Adaptive Mechanisms:
- Per-sensor Kalman filters with dynamic covariance adaptation
- RLS model updates for temperature-load relationships
- Confidence interval calculation based on model variance
"""

from datetime import datetime
import time
import numpy as np

from filters.kalman import ScalarKalmanFilter
from filters.rls import RecursiveLeastSquares
from models import RawPacket
from tinyml.inference import TinyMLModel


class EdgePipeline:
    def __init__(self, milkv_id: str, model_path: str):
        self.milkv_id = milkv_id
        self.temp_filters = {}
        self.voltage_filters = {}
        self.current_filters = {}
        self.rls_models = {}
        self.tinyml = TinyMLModel(model_path=model_path)

    def _get_sensor_filter(self, state: dict, sensor_id: str) -> ScalarKalmanFilter:
        if sensor_id not in state:
            state[sensor_id] = ScalarKalmanFilter(q=0.02, r=0.8)
        return state[sensor_id]

    def _get_sensor_rls(self, sensor_id: str) -> RecursiveLeastSquares:
        if sensor_id not in self.rls_models:
            self.rls_models[sensor_id] = RecursiveLeastSquares(n_features=2, forgetting=0.995)
        return self.rls_models[sensor_id]

    def _derive_control_action(self, ml_output: dict, temp_c: float, current_a: float) -> dict:
        risk_class = str(ml_output.get("risk_class", "Watch"))

        if risk_class in ["Alarm", "Critical"] or temp_c >= 58.0:
            return {
                "primary_action": "Critical Shutdown",
                "load_reduction_pct": 100,
                "cooling_fan_pwm_pct": 100,
                "relay_trip": True,
                "reason": "Critical thermal/load condition",
            }

        if risk_class in ["Warning", "High"] or temp_c >= 48.0 or current_a >= 140.0:
            return {
                "primary_action": "Aggressive Cooling & Derate",
                "load_reduction_pct": 40,
                "cooling_fan_pwm_pct": 80,
                "relay_trip": False,
                "reason": "Preventive correction for elevated thermal/load stress",
            }

        if temp_c >= 42.0 or current_a >= 100.0:
            return {
                "primary_action": "Mild Derate",
                "load_reduction_pct": 15,
                "cooling_fan_pwm_pct": 45,
                "relay_trip": False,
                "reason": "Early correction to stabilize pack",
            }

        return {
            "primary_action": "Normal Operation",
            "load_reduction_pct": 0,
            "cooling_fan_pwm_pct": 0,
            "relay_trip": False,
            "reason": "Operating in safe zone",
        }

    def process(self, payload: dict) -> dict:
        t0 = time.perf_counter()
        packet = RawPacket.from_dict(payload)

        temp_kf = self._get_sensor_filter(self.temp_filters, packet.sensor_id)
        volt_kf = self._get_sensor_filter(self.voltage_filters, packet.sensor_id)
        curr_kf = self._get_sensor_filter(self.current_filters, packet.sensor_id)

        temp_filtered = float(temp_kf.update(packet.temperature_c))
        voltage_filtered = float(volt_kf.update(packet.voltage_v))
        current_filtered = float(curr_kf.update(packet.current_a))

        # RLS for adaptive voltage estimate using [1, current] -> voltage
        x_vec = np.array([1.0, current_filtered])
        rls = self._get_sensor_rls(packet.sensor_id)
        rls_out = rls.update(x_vec, voltage_filtered)

        ml_input = {
            "temperature_c": temp_filtered,
            "voltage_v": voltage_filtered,
            "current_a": current_filtered,
            "humidity_pct": packet.humidity_pct,
            "soc_pct": packet.soc_pct,
        }
        ml_output = self.tinyml.predict(ml_input)
        control_action = self._derive_control_action(ml_output, temp_filtered, current_filtered)

        latency_ms = int((time.perf_counter() - t0) * 1000)

        doc = {
            "timestamp_utc": packet.timestamp_utc,
            "ingested_at_utc": datetime.utcnow().isoformat() + "Z",
            "sensor_id": packet.sensor_id,
            "sequence_id": packet.sequence_id,
            "raw_data": {
                "temperature_c": packet.temperature_c,
                "voltage_v": packet.voltage_v,
                "current_a": packet.current_a,
                "humidity_pct": packet.humidity_pct,
                "soc_pct": packet.soc_pct,
                "ambient_temp_c": packet.ambient_temp_c,
                "battery_location": packet.battery_location,
            },
            "filtered_data": {
                "temperature_c": round(temp_filtered, 4),
                "voltage_v": round(voltage_filtered, 4),
                "current_a": round(current_filtered, 4),
            },
            "estimation": {
                "theta0": round(float(rls_out["theta"][0]), 6),
                "theta1": round(float(rls_out["theta"][1]), 6),
                "voltage_estimate_v": round(float(rls_out["y_hat"]), 4),
                "residual": round(float(rls_out["residual"]), 4),
            },
            "ml_output": ml_output,
            "control_action": control_action,
            "edge_meta": {
                "milkv_id": self.milkv_id,
                "pipeline_latency_ms": latency_ms,
            },
        }
        return doc

    def predict_from_raw_doc(self, raw_doc: dict) -> dict:
        raw_data = raw_doc.get("raw_data", {})
        payload = {
            "sensor_id": raw_doc.get("sensor_id"),
            "sequence_id": raw_doc.get("sequence_id"),
            "timestamp_utc": raw_doc.get("timestamp_utc"),
            "temperature_c": raw_data.get("temperature_c"),
            "voltage_v": raw_data.get("voltage_v"),
            "current_a": raw_data.get("current_a"),
            "humidity_pct": raw_data.get("humidity_pct"),
            "soc_pct": raw_data.get("soc_pct"),
            "ambient_temp_c": raw_data.get("ambient_temp_c"),
            "battery_location": raw_data.get("battery_location"),
        }
        enriched = self.process(payload)

        return {
            "raw_ref_id": str(raw_doc.get("_id")),
            "timestamp_utc": raw_doc.get("timestamp_utc"),
            "sensor_id": raw_doc.get("sensor_id"),
            "sequence_id": raw_doc.get("sequence_id"),
            "predicted_at_utc": datetime.utcnow().isoformat() + "Z",
            "filtered_data": enriched.get("filtered_data", {}),
            "estimation": enriched.get("estimation", {}),
            "ml_output": enriched.get("ml_output", {}),
            "control_action": enriched.get("control_action", {}),
            "edge_meta": enriched.get("edge_meta", {}),
        }
