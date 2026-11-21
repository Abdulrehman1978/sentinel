#!/usr/bin/env bash
set -e

echo "=========================================================="
echo "CHAOS CHECK 1: MLflow Registry Down Runtime Independence"
echo "=========================================================="
docker stop sentinel-mlflow
echo "MLflow stopped."

echo "Checking /healthz:"
curl -i -s http://localhost:8000/healthz | head -n 5
echo ""
echo "Checking /readyz:"
curl -i -s http://localhost:8000/readyz | head -n 5
echo ""
echo "Executing prediction scoring while MLflow is down:"
curl -s -X POST http://localhost:8000/v1/predict \
  -H "Content-Type: application/json" \
  -d '{
    "step": 50,
    "type": "PAYMENT",
    "amount": 125.0,
    "nameOrig": "C_TEST_MLFLOW_DOWN",
    "oldbalanceOrg": 500.0,
    "nameDest": "M_TEST",
    "oldbalanceDest": 0.0
  }' | python3 -m json.tool

echo "Restarting MLflow..."
docker start sentinel-mlflow
echo "MLflow restarted."
echo ""

echo "=========================================================="
echo "CHAOS CHECK 2: PostgreSQL Down (Drop-and-Count Verification)"
echo "=========================================================="
echo "Initial dropped metric counter:"
curl -s http://localhost:8000/metrics | grep 'sentinel_predictions_logging_dropped_total' || true

docker stop sentinel-postgres
echo "PostgreSQL stopped."

echo "Executing prediction scoring while PostgreSQL is down (should not block or fail request):"
curl -s -X POST http://localhost:8000/v1/predict \
  -H "Content-Type: application/json" \
  -d '{
    "step": 60,
    "type": "PAYMENT",
    "amount": 250.0,
    "nameOrig": "C_TEST_PG_DOWN",
    "oldbalanceOrg": 1000.0,
    "nameDest": "M_TEST",
    "oldbalanceDest": 0.0
  }' | python3 -m json.tool

echo "Waiting 1 second for queue worker batch flush attempt..."
sleep 1

echo "Checking dropped logs metric in /metrics:"
curl -s http://localhost:8000/metrics | grep 'sentinel_predictions_logging_dropped_total'

echo "Restarting PostgreSQL..."
docker start sentinel-postgres
echo "PostgreSQL restarted."
