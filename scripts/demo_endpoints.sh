#!/usr/bin/env bash
set -e

echo "=== 1. Health & Readiness Probes ==="
curl -i -s http://localhost:8000/healthz
echo ""
curl -i -s http://localhost:8000/readyz
echo ""

echo "=== 2. Single Prediction with Shadow Mode (/v1/predict) ==="
curl -s -X POST http://localhost:8000/v1/predict \
  -H "Content-Type: application/json" \
  -d '{
    "step": 150,
    "type": "TRANSFER",
    "amount": 250000.0,
    "nameOrig": "C10001",
    "oldbalanceOrg": 250000.0,
    "nameDest": "M20001",
    "oldbalanceDest": 0.0
  }' | python3 -m json.tool
echo ""

echo "=== 3. Batch Prediction (/v1/predict:batch) ==="
curl -s -X POST http://localhost:8000/v1/predict:batch \
  -H "Content-Type: application/json" \
  -d '{
    "transactions": [
      {
        "step": 12,
        "type": "PAYMENT",
        "amount": 1050.50,
        "nameOrig": "C99901",
        "oldbalanceOrg": 5000.0,
        "nameDest": "M88801",
        "oldbalanceDest": 0.0
      },
      {
        "step": 200,
        "type": "TRANSFER",
        "amount": 900000.0,
        "nameOrig": "C99902",
        "oldbalanceOrg": 900000.0,
        "nameDest": "C88802",
        "oldbalanceDest": 0.0
      }
    ]
  }' | python3 -m json.tool
echo ""

echo "=== 4. Payload Size Limit Guard (RFC 7807 413 Payload Too Large) ==="
python3 -c '
import urllib.request, json
big_padding = "X" * 70000
payload = json.dumps({
    "step": 1,
    "type": "PAYMENT",
    "amount": 10.0,
    "nameOrig": big_padding,
    "oldbalanceOrg": 100.0,
    "nameDest": "M01",
    "oldbalanceDest": 0.0
}).encode("utf-8")

req = urllib.request.Request("http://localhost:8000/v1/predict", data=payload, headers={"Content-Type": "application/json"})
try:
    urllib.request.urlopen(req)
except urllib.error.HTTPError as e:
    print(f"Status Code: {e.code}")
    print(e.read().decode())
'
echo ""

echo "=== 5. Rate Limiting Guard (RFC 7807 429 Too Many Requests) ==="
python3 -c '
import urllib.request, json
payload = json.dumps({
    "step": 1,
    "type": "PAYMENT",
    "amount": 10.0,
    "nameOrig": "C01",
    "oldbalanceOrg": 100.0,
    "nameDest": "M01",
    "oldbalanceDest": 0.0
}).encode("utf-8")

got_429 = False
for i in range(250):
    req = urllib.request.Request("http://localhost:8000/v1/predict", data=payload, headers={"Content-Type": "application/json"})
    try:
        urllib.request.urlopen(req)
    except urllib.error.HTTPError as e:
        if e.code == 429:
            print(f"Triggered 429 on request {i+1}!")
            print(e.read().decode())
            got_429 = True
            break
if not got_429:
    print("Warning: 429 not triggered within 250 requests")
'
echo ""

echo "=== 6. Out-of-Range & Null Feature Telemetry in /metrics ==="
# Trigger an out-of-range transaction (amount > 10,000,000 and oldbalanceOrg > 50,000,000)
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
  }' > /dev/null

curl -s http://localhost:8000/metrics | grep -E 'sentinel_feature_out_of_range_total|sentinel_feature_null_count_total' | grep -v '#'
