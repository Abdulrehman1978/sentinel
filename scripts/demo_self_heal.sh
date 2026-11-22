#!/usr/bin/env bash
set -euo pipefail

# scripts/demo_self_heal.sh
# Demonstrates Argo CD declarative self-healing and drift reconciliation:
# 1. Shows current state (replicas: 1)
# 2. Injects manual drift via kubectl scale to 3 replicas
# 3. Times how fast Argo CD application-controller detects the drift and restores desired state (replicas: 1)

export PATH="/home/abdulrehman/.local/bin:$PATH"

GREEN='\033[0;32m'
BLUE='\033[0;34m'
YELLOW='\033[1;33m'
NC='\033[0m'

log_info() { echo -e "${BLUE}[INFO]${NC} $1"; }
log_pass() { echo -e "${GREEN}[PASS]${NC} $1"; }
log_warn() { echo -e "${YELLOW}[WARN]${NC} $1"; }

DEPLOYMENT="inference-api"
NAMESPACE="sentinel-serving"

log_info "Starting Argo CD Self-Healing Demonstration..."
log_info "Target: deployment/${DEPLOYMENT} in namespace '${NAMESPACE}'"

INITIAL_REPLICAS=$(kubectl get deployment "${DEPLOYMENT}" -n "${NAMESPACE}" -o jsonpath='{.spec.replicas}')
log_info "Initial desired replicas in cluster: ${INITIAL_REPLICAS}"

log_info "Injecting manual configuration drift: Scaling to 3 replicas via kubectl..."
kubectl scale deployment "${DEPLOYMENT}" -n "${NAMESPACE}" --replicas=3

CURRENT_REPLICAS=$(kubectl get deployment "${DEPLOYMENT}" -n "${NAMESPACE}" -o jsonpath='{.spec.replicas}')
log_warn "Manual drift injected! Live cluster desired replicas: ${CURRENT_REPLICAS}"

START_TIME=$(date +%s%N)
log_info "Monitoring Argo CD automated reconciliation (selfHeal: true)..."

TIMEOUT_SECONDS=60
ELAPSED=0
REVERTED=0

while [ $ELAPSED -lt $TIMEOUT_SECONDS ]; do
    REPLICAS=$(kubectl get deployment "${DEPLOYMENT}" -n "${NAMESPACE}" -o jsonpath='{.spec.replicas}')
    if [ "$REPLICAS" -eq 1 ]; then
        END_TIME=$(date +%s%N)
        DURATION_MS=$(( (END_TIME - START_TIME) / 1000000 ))
        log_pass "Argo CD Self-Healing detected and reverted drift!"
        log_pass "Replicas restored to 1 in ${DURATION_MS} ms (~$(( DURATION_MS / 1000 )) seconds)."
        REVERTED=1
        break
    fi
    sleep 1
    ELAPSED=$(( ELAPSED + 1 ))
    echo -n "."
done

echo ""

if [ $REVERTED -ne 1 ]; then
    echo -e "\033[0;31m[FAIL]\033[0m Argo CD did not self-heal within ${TIMEOUT_SECONDS}s"
    exit 1
fi

log_info "Current Deployment Status:"
kubectl get deployment "${DEPLOYMENT}" -n "${NAMESPACE}"

log_info "Argo CD Application Status:"
kubectl get application sentinel-platform -n argocd -o jsonpath='{"Sync Status: "}{.status.sync.status}{"\nHealth Status: "}{.status.health.status}{"\n"}'

log_pass "Self-healing demonstration completed successfully!"
