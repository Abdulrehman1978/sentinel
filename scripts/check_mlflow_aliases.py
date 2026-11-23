#!/usr/bin/env python3
import os

from mlflow.tracking import MlflowClient

tracking_uri = os.environ.get("MLFLOW_TRACKING_URI", "http://127.0.0.1:5000")
client = MlflowClient(tracking_uri=tracking_uri)
model_name = "sentinel-fraud-model"
versions = client.search_model_versions(f"name='{model_name}'")
print(f"=== Model Versions for {model_name} ===")
for v in versions:
    info = f"Version: {v.version}, RunID: {v.run_id}, Aliases: {v.aliases}"
    print(f"{info}, Stage: {v.current_stage}")

champ = client.get_model_version_by_alias(model_name, "champion")
print(f"Champion Alias -> Version {champ.version} (RunID: {champ.run_id})")

try:
    challenger = client.get_model_version_by_alias(model_name, "challenger")
    print(f"Challenger Alias -> Version {challenger.version} (RunID: {challenger.run_id})")
except Exception as e:
    print(f"Challenger Alias error: {e}")
