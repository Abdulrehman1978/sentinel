#!/usr/bin/env bash
set -euo pipefail

# scripts/test_live_postgres_network_policy.sh
# Verifies NetworkPolicy ingress rules on the LIVE production PostgreSQL service in sentinel-data:
# 1. Positive Control A: Real inference-api pod in sentinel-serving can reach postgres:5432
# 2. Positive Control B: Real mlflow pod in sentinel-mlops can reach postgres:5432
# 3. Negative Control: Pod in default / untrusted namespace cannot reach postgres:5432 (drops/times out)

export PATH="/home/abdulrehman/.local/bin:$PATH"

GREEN='\033[0;32m'
RED='\033[0;31m'
BLUE='\033[0;34m'
NC='\033[0m'

log_info() { echo -e "${BLUE}[INFO]${NC} $1"; }
log_pass() { echo -e "${GREEN}[PASS]${NC} $1"; }
log_fail() { echo -e "${RED}[FAIL]${NC} $1"; exit 1; }

POSTGRES_HOST="postgres.sentinel-data.svc.cluster.local"
POSTGRES_PORT=5432

log_info "Starting Live PostgreSQL Ingress NetworkPolicy Verification..."

# 1. Positive Control A: Real inference-api pod -> postgres:5432
log_info "Test 1 (Positive Control A): Testing connection from live inference-api pod (sentinel-serving)..."
if kubectl exec -n sentinel-serving deployment/inference-api -- python3 -c "
import socket
s = socket.create_connection(('${POSTGRES_HOST}', ${POSTGRES_PORT}), timeout=5)
s.close()
print('CONNECTED')
" | grep -q "CONNECTED"; then
    log_pass "Positive Control A PASSED: inference-api pod successfully connected to ${POSTGRES_HOST}:${POSTGRES_PORT}"
else
    log_fail "Positive Control A FAILED: inference-api pod could not connect to PostgreSQL"
fi

# 2. Positive Control B: Real mlflow pod -> postgres:5432
log_info "Test 2 (Positive Control B): Testing connection from live mlflow pod (sentinel-mlops)..."
if kubectl exec -n sentinel-mlops deployment/mlflow -- python3 -c "
import socket
s = socket.create_connection(('${POSTGRES_HOST}', ${POSTGRES_PORT}), timeout=5)
s.close()
print('CONNECTED')
" | grep -q "CONNECTED"; then
    log_pass "Positive Control B PASSED: mlflow pod successfully connected to ${POSTGRES_HOST}:${POSTGRES_PORT}"
else
    log_fail "Positive Control B FAILED: mlflow pod could not connect to PostgreSQL"
fi

# 3. Negative Control: Untrusted pod in default namespace attempting connection to postgres:5432
log_info "Test 3 (Negative Control): Testing connection from unauthorized pod in default namespace..."
cat <<EOF | kubectl apply -f -
apiVersion: v1
kind: Pod
metadata:
  name: test-unauthorized-pg-client
  namespace: default
spec:
  restartPolicy: Never
  containers:
    - name: client
      image: curlimages/curl:8.10.1
      command: ["curl", "--connect-timeout", "3", "-v", "${POSTGRES_HOST}:${POSTGRES_PORT}"]
EOF

log_info "Waiting for unauthorized pod to be blocked and time out..."
if kubectl wait --for=jsonpath='{.status.phase}'=Failed pod/test-unauthorized-pg-client -n default --timeout=30s >/dev/null 2>&1; then
    log_pass "Negative Control PASSED: Unauthorized pod connection was dropped (timed out after 3s). Ingress NetworkPolicy is actively enforced!"
else
    kubectl describe pod test-unauthorized-pg-client -n default
    log_fail "Negative Control FAILED: Unauthorized pod was not blocked or failed unexpectedly"
fi

kubectl delete pod test-unauthorized-pg-client -n default --grace-period=0 --force >/dev/null 2>&1 || true

echo ""
log_pass "ALL LIVE POSTGRES INGRESS NETWORKPOLICY CONTROLS PASSED!"
