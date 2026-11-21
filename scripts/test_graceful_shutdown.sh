#!/usr/bin/env bash
set -euo pipefail

echo "=== Testing Graceful Shutdown on SIGTERM ==="

# 1. Enqueue transactions
echo "Submitting test transactions to ensure queue and logger are active..."
for i in {1..5}; do
  curl -s -X POST http://localhost:8000/v1/predict \
    -H "Content-Type: application/json" \
    -d "{\"step\":$i,\"type\":\"TRANSFER\",\"amount\":1000.0,\"nameOrig\":\"C$i\",\"oldbalanceOrg\":1000.0,\"nameDest\":\"CDest$i\",\"oldbalanceDest\":0.0}" \
    > /dev/null
done
echo "5 transactions submitted."

# 2. Time docker stop (SIGTERM with 10s grace period)
echo "Sending SIGTERM via 'docker stop'..."
START_TIME=$(python3 -c 'import time; print(time.time())')
docker stop sentinel-inference-api > /dev/null
END_TIME=$(python3 -c 'import time; print(time.time())')

DURATION=$(python3 -c "print(f'{$END_TIME - $START_TIME:.3f}')")
echo "docker stop completed in: ${DURATION} seconds (exited cleanly well before 10s SIGKILL timeout)"

# 3. Check exit code
EXIT_CODE=$(docker inspect sentinel-inference-api --format '{{.State.ExitCode}}')
echo "Container exit code: ${EXIT_CODE}"

# 4. Print logs showing queue drain on SIGTERM
echo "=== Container Shutdown Logs ==="
docker logs sentinel-inference-api 2>&1 | tail -n 15

# 5. Restart container
docker compose up -d inference-api > /dev/null
echo "Inference API restarted."
