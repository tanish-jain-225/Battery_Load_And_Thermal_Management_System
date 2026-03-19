"""
Model Training Module - Thermal Stress Classification
Part of: AI-Driven Battery Load and Thermal Stress Monitoring System

Functionality:
- Train RandomForest classifier on battery thermal stress datasets
- Generate synthetic training data from charge profiles
- Evaluate model performance (accuracy, F1-score)
- Export model and metadata for edge deployment
- Supports multiple thermal risk classes: Low, Medium, High, Critical

Model Output:
- Trained RFC model (joblib format for edge compatibility)
- Feature encoders and scalers for preprocessing
- Model metadata (accuracy, feature importance, feature order)
"""

import argparse
import json
import os
from datetime import datetime

import joblib
import numpy as np
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import accuracy_score, f1_score
from sklearn.model_selection import train_test_split
from sklearn.preprocessing import LabelEncoder, StandardScaler


BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DEFAULT_CSV_PATH = os.path.join(BASE_DIR, "EV_Battery_Charging_5000_Extended.csv")
DEFAULT_OUTPUT_DIR = os.path.join(BASE_DIR, "tinyml")


def make_synthetic_dataset(n_samples: int, random_state: int = 42):
    rng = np.random.default_rng(seed=random_state)

    temperature = rng.uniform(20.0, 70.0, n_samples)
    voltage = rng.uniform(280.0, 430.0, n_samples)
    current = rng.uniform(0.0, 220.0, n_samples)
    humidity = rng.uniform(20.0, 90.0, n_samples)
    soc = rng.uniform(0.0, 100.0, n_samples)

    score = np.zeros(n_samples)
    score += np.maximum(0.0, (temperature - 42.0) / 23.0) * 0.45
    score += np.maximum(0.0, np.abs(voltage - 360.0) / 90.0) * 0.2
    score += np.maximum(0.0, current / 260.0) * 0.2
    score += np.maximum(0.0, (humidity - 70.0) / 30.0) * 0.1
    score += np.maximum(0.0, (25.0 - soc) / 25.0) * 0.05
    score = np.clip(score, 0.0, 1.0)

    labels = np.where(score >= 0.72, "Alarm", np.where(score >= 0.43, "Warning", "Watch"))

    x = np.column_stack([temperature, voltage, current, humidity, soc])
    feature_order = [
        "temperature_c",
        "voltage_v",
        "current_a",
        "humidity_pct",
        "soc_pct",
    ]
    return x, labels, feature_order


def load_csv_dataset(csv_path: str):
    import pandas as pd

    df = pd.read_csv(csv_path)

    # Supports EV_Battery_Charging_5000_Extended.csv schema directly.
    required_core_cols = ["AvgTemp_C", "PackVoltage_V", "ChargeCurrent_A", "SOC_%"]

    label_col = "EventFlag" if "EventFlag" in df.columns else "risk_class" if "risk_class" in df.columns else None
    if label_col is None:
        raise ValueError("CSV missing required label column: EventFlag or risk_class")

    missing_cols = [c for c in required_core_cols if c not in df.columns]
    if missing_cols:
        raise ValueError(
            "CSV missing required columns: "
            + ", ".join(missing_cols)
            + " | required: AvgTemp_C, PackVoltage_V, ChargeCurrent_A, SOC_%"
        )

    # Build humidity proxy when dataset does not provide Humidity_%.
    if "Humidity_%" in df.columns:
        humidity = pd.to_numeric(df["Humidity_%"], errors="coerce").fillna(50.0)
    elif "humidity" in df.columns:
        humidity = pd.to_numeric(df["humidity"], errors="coerce").fillna(50.0)
    elif "MoistureDetected" in df.columns:
        moisture = df["MoistureDetected"]
        if moisture.dtype == bool:
            moisture_bool = moisture
        else:
            moisture_bool = moisture.astype(str).str.strip().str.lower().isin(["1", "true", "yes", "y"]) 
        # Approximate humidity for model compatibility in datasets without direct humidity.
        humidity = np.where(moisture_bool, 75.0, 45.0)
    else:
        humidity = np.full(shape=len(df), fill_value=50.0)

    # Normalize to edge runtime feature names.
    df_features = pd.DataFrame(
        {
            "temperature_c": pd.to_numeric(df["AvgTemp_C"], errors="coerce"),
            "voltage_v": pd.to_numeric(df["PackVoltage_V"], errors="coerce"),
            "current_a": pd.to_numeric(df["ChargeCurrent_A"], errors="coerce"),
            "humidity_pct": pd.to_numeric(humidity, errors="coerce"),
            "soc_pct": pd.to_numeric(df["SOC_%"], errors="coerce"),
        }
    ).ffill().bfill().fillna(0.0)

    feature_order = [
        "temperature_c",
        "voltage_v",
        "current_a",
        "humidity_pct",
        "soc_pct",
    ]

    x = df_features[feature_order].to_numpy(dtype=float)
    y = df[label_col].astype(str).to_numpy()
    return x, y, feature_order


def train_and_save(x, y, feature_order, output_dir: str, random_state: int = 42):
    os.makedirs(output_dir, exist_ok=True)

    encoder = LabelEncoder()
    y_enc = encoder.fit_transform(y)

    x_train, x_test, y_train, y_test = train_test_split(
        x, y_enc, test_size=0.2, random_state=random_state, stratify=y_enc
    )

    scaler = StandardScaler()
    x_train_scaled = scaler.fit_transform(x_train)
    x_test_scaled = scaler.transform(x_test)

    model = RandomForestClassifier(
        n_estimators=250,
        max_depth=16,
        min_samples_split=4,
        random_state=random_state,
        class_weight="balanced",
    )
    model.fit(x_train_scaled, y_train)

    pred = model.predict(x_test_scaled)
    acc = accuracy_score(y_test, pred)
    f1 = f1_score(y_test, pred, average="weighted")

    model_path = os.path.join(output_dir, "model.pkl")
    scaler_path = os.path.join(output_dir, "scaler.pkl")
    labels_path = os.path.join(output_dir, "label_encoder.pkl")
    order_path = os.path.join(output_dir, "feature_order.json")
    info_path = os.path.join(output_dir, "model_info.json")

    joblib.dump(model, model_path)
    joblib.dump(scaler, scaler_path)
    joblib.dump(encoder, labels_path)

    with open(order_path, "w", encoding="utf-8") as f:
        json.dump(feature_order, f, indent=2)

    model_info = {
        "model_version": f"rf-{datetime.utcnow().strftime('%Y%m%d%H%M%S')}",
        "trained_at_utc": datetime.utcnow().isoformat() + "Z",
        "accuracy": round(float(acc), 6),
        "f1_weighted": round(float(f1), 6),
        "classes": [str(c) for c in encoder.classes_],
        "n_features": len(feature_order),
        "feature_order": feature_order,
    }
    with open(info_path, "w", encoding="utf-8") as f:
        json.dump(model_info, f, indent=2)

    print("Training complete")
    print(f"Accuracy: {acc:.4f}")
    print(f"F1-weighted: {f1:.4f}")
    print(f"Saved model artifacts to: {output_dir}")
    print(f"- {model_path}")
    print(f"- {scaler_path}")
    print(f"- {labels_path}")
    print(f"- {order_path}")
    print(f"- {info_path}")


def main():
    parser = argparse.ArgumentParser(description="Train edge risk model and export artifacts")
    parser.add_argument(
        "--csv",
        type=str,
        default=DEFAULT_CSV_PATH,
        help="CSV path (defaults to edge_milkv/EV_Battery_Charging_5000_Extended.csv)",
    )
    parser.add_argument(
        "--output-dir",
        type=str,
        default=DEFAULT_OUTPUT_DIR,
        help="Directory where model artifacts will be written (defaults to edge_milkv/tinyml)",
    )
    parser.add_argument("--samples", type=int, default=6000, help="Synthetic sample count when CSV is not supplied")
    args = parser.parse_args()

    csv_path = args.csv if os.path.isabs(args.csv) else os.path.join(BASE_DIR, args.csv)
    output_dir = args.output_dir if os.path.isabs(args.output_dir) else os.path.join(BASE_DIR, args.output_dir)

    if csv_path and os.path.exists(csv_path):
        print(f"Using CSV dataset: {csv_path}")
        x, y, feature_order = load_csv_dataset(csv_path)
    else:
        print(f"CSV not found at {csv_path}, using synthetic dataset")
        x, y, feature_order = make_synthetic_dataset(args.samples)

    train_and_save(x, y, feature_order, output_dir=output_dir)


if __name__ == "__main__":
    main()
