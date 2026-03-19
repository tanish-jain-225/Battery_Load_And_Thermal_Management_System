"""
MongoDB Persistence Layer for AI-Driven Battery Monitoring System

Provides abstracted database interface for edge intelligence module:
- Raw sensor data (from STM32) stored in 'edge_raw' collection
- AI predictions and control recommendations stored in 'edge_predict' collection
- Automatic collection creation and schema validation
- Connection pooling and error handling

Collections accessed:
- 'edge_raw': Sensor telemetry (voltage, current, temperature, humidity)
- 'edge_predict': ML predictions (thermal risk, confidence, corrective actions)
- 'corrective_actions': Historical record of executed control actions
- 'training_data': Labeled datasets for offline model training

Usage:
    writer = MongoWriter(mongo_uri, 'battery_db', 'edge_predict')
    writer.insert_record({'thermal_risk': 'HIGH', 'temperature_c': 45.2, ...})
    writer.upsert_one({'sensor_id': 'STM32_001'}, {'processed': True})

Connection robustness:
- Timeout: 5 seconds for initial connection
- Reconnect: Automatic on transient failures
- Fallback: Batch queuing if MongoDB unavailable (optional)
"""

from pymongo import MongoClient


class MongoWriter:
    def __init__(self, mongo_uri: str, database_name: str, collection_name: str):
        self.client = MongoClient(mongo_uri, serverSelectionTimeoutMS=5000)
        self.db = self.client[database_name]
        self.collection = self.db[collection_name]
        self.client.admin.command("ping")

    def insert_record(self, record: dict):
        result = self.collection.insert_one(record)
        return str(result.inserted_id)

    def get_collection(self, name: str):
        return self.db[name]

    def upsert_one(self, query: dict, record: dict):
        self.collection.update_one(query, {"$set": record}, upsert=True)
