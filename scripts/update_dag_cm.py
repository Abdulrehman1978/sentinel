#!/usr/bin/env python3
"""Update airflow-dags-configmap.yaml with all DAG source files and apply to cluster."""

import subprocess
from pathlib import Path

cm_path = Path("infra/k8s/base/mlops/airflow-dags-configmap.yaml")

dags = [
    ("pipelines/dags/retrain_and_gate.py", "retrain_and_gate.py"),
    ("pipelines/dags/ingest_validate.py", "ingest_validate.py"),
    ("pipelines/dags/scheduled_retrain.py", "scheduled_retrain.py"),
    ("pipelines/dags/retrain_on_drift.py", "retrain_on_drift.py"),
]

header = """apiVersion: v1
kind: ConfigMap
metadata:
  name: airflow-dags
  namespace: sentinel-mlops
  labels:
    app.kubernetes.io/name: airflow
    app.kubernetes.io/part-of: sentinel
data:
"""

out_parts = [header]
for file_path, key in dags:
    content = Path(file_path).read_text(encoding="utf-8")
    out_parts.append(f"  {key}: |\n")
    for line in content.splitlines():
        out_parts.append(f"    {line}\n")

cm_path.write_text("".join(out_parts), encoding="utf-8")
print(f"Updated {cm_path}")

subprocess.run(["kubectl", "apply", "-f", str(cm_path)], check=True)
print("Applied to Kubernetes")
