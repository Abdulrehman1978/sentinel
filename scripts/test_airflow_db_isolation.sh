#!/usr/bin/env bash
set -euo pipefail

AIRFLOW_POD=$(kubectl get pods -n sentinel-mlops -l app.kubernetes.io/name=airflow -o jsonpath='{.items[0].metadata.name}')

kubectl exec -n sentinel-mlops "${AIRFLOW_POD}" -c airflow -- python3 -c '
import psycopg2, os

pw = os.environ["AIRFLOW__DATABASE__SQL_ALCHEMY_CONN"].split(":")[2].split("@")[0]

for db in ["sentinel_airflow", "sentinel", "mlflow"]:
    try:
        conn = psycopg2.connect(host="postgres.sentinel-data.svc.cluster.local", port=5432, user="airflow_user", password=pw, dbname=db, connect_timeout=3)
        print(f"airflow_user -> {db}: SUCCESS (Connected)")
        conn.close()
    except Exception as e:
        err = str(e).strip().splitlines()[0]
        print(f"airflow_user -> {db}: DENIED ({err})")
'
