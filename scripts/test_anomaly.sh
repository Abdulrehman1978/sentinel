#!/usr/bin/env bash
curl -s -X POST http://localhost:8000/v1/predict \
  -H "Content-Type: application/json" \
  -d '{
    "step": 10,
    "type": "TRANSFER",
    "amount": 99000000.0,
    "nameOrig": "C_ANOMALY",
    "oldbalanceOrg": 99000000.0,
    "nameDest": "M_ANOMALY",
    "oldbalanceDest": 99000000.0
  }' | python3 -m json.tool

echo "--- NON-ZERO ANOMALY METRICS ---"
curl -s http://localhost:8000/metrics | grep -E 'sentinel_feature_out_of_range_total' | grep -v ' 0.0' | grep -v '#'
