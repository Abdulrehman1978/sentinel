#!/usr/bin/env bash
set -euo pipefail

echo "=== 1. Checking MLflow and Inference API Pods ==="
kubectl get pods -n sentinel-mlops -l app.kubernetes.io/name=mlflow
kubectl get pods -n sentinel-serving -l app.kubernetes.io/name=inference-api

INF_POD=$(kubectl get pods -n sentinel-serving -l app.kubernetes.io/name=inference-api -o jsonpath='{.items[0].metadata.name}')
PG_POD=$(kubectl get pods -n sentinel-data -l app.kubernetes.io/name=postgres -o jsonpath='{.items[0].metadata.name}')

echo ""
echo "=== 2. Postgres Row Count Before Prediction ==="
COUNT_BEFORE=$(kubectl exec -n sentinel-data "${PG_POD}" -- psql -U sentinel -d sentinel -t -A -c 'SELECT count(*) FROM prediction_logs;')
echo "prediction_logs count before: ${COUNT_BEFORE}"

echo ""
echo "=== 3. Sending POST /v1/predict to Inference API ==="
kubectl exec -n sentinel-serving "${INF_POD}" -- python3 -c '
import urllib.request, json

payload = {
    "step": 1,
    "type": "TRANSFER",
    "amount": 250000.0,
    "nameOrig": "C9999999",
    "oldbalanceOrg": 250000.0,
    "nameDest": "C8888888",
    "oldbalanceDest": 0.0
}

req = urllib.request.Request(
    "http://127.0.0.1:8000/v1/predict",
    data=json.dumps(payload).encode("utf-8"),
    headers={"Content-Type": "application/json"}
)

with urllib.request.urlopen(req) as resp:
    print(f"Status Code: {resp.status}")
    print("Response Body:")
    print(resp.read().decode())
'

echo ""
echo "=== 4. Waiting 2s for Async Batch Logger to Flush ==="
sleep 2

echo ""
echo "=== 5. Postgres Row Count After Prediction ==="
COUNT_AFTER=$(kubectl exec -n sentinel-data "${PG_POD}" -- psql -U sentinel -d sentinel -t -A -c 'SELECT count(*) FROM prediction_logs;')
echo "prediction_logs count after: ${COUNT_AFTER}"

echo ""
echo "=== 6. Most Recent Logged Prediction Record ==="
kubectl exec -n sentinel-data "${PG_POD}" -- psql -U sentinel -d sentinel -c 'SELECT request_id, timestamp, model_name, model_version, score, decision, latency_ms FROM prediction_logs ORDER BY timestamp DESC LIMIT 1;'
