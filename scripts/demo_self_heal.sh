#!/usr/bin/env bash
set -euo pipefail

# scripts/demo_self_heal.sh
# Demonstrates Argo CD declarative self-healing and drift reconciliation:
# 1. Shows initial state (spec.replicas: 1)
# 2. Injects manual drift via kubectl scale to 3 replicas
# 3. Explicitly verifies that drift was registered by the Kubernetes API server (spec.replicas == 3)
# 4. Times how fast Argo CD application-controller detects the informer event and reconciles desired state
# 5. Displays exact Argo CD Application events proving automated sync execution

export PATH="/home/abdulrehman/.local/bin:$PATH"

GREEN='\033[0;32m'
BLUE='\033[0;34m'
YELLOW='\033[1;33m'
RED='\033[0;31m'
NC='\033[0m'

log_info() { echo -e "${BLUE}[INFO]${NC} $1"; }
log_pass() { echo -e "${GREEN}[PASS]${NC} $1"; }
log_warn() { echo -e "${YELLOW}[WARN]${NC} $1"; }
log_err()  { echo -e "${RED}[ERROR]${NC} $1"; }

DEPLOYMENT="inference-api"
NAMESPACE="sentinel-serving"

log_info "=== Starting Argo CD Declarative Self-Healing Demonstration ==="
log_info "Target: deployment/${DEPLOYMENT} in namespace '${NAMESPACE}'"

INITIAL_REPLICAS=$(kubectl get deployment "${DEPLOYMENT}" -n "${NAMESPACE}" -o jsonpath='{.spec.replicas}')
log_info "Initial desired replicas in cluster: ${INITIAL_REPLICAS}"

if [ "${INITIAL_REPLICAS}" -ne 1 ]; then
    log_warn "Resetting deployment to 1 replica before benchmark..."
    kubectl scale deployment "${DEPLOYMENT}" -n "${NAMESPACE}" --replicas=1
    sleep 2
fi

log_info "Injecting manual configuration drift: Scaling to 3 replicas via kubectl..."
T0=$(date +%s%N)
kubectl scale deployment "${DEPLOYMENT}" -n "${NAMESPACE}" --replicas=3

# Step 1: Wait until API server confirms the drift has taken effect (prevent premature loop exit)
DRIFT_CONFIRMED=0
for i in {1..30}; do
    CURRENT_REPLICAS=$(kubectl get deployment "${DEPLOYMENT}" -n "${NAMESPACE}" -o jsonpath='{.spec.replicas}')
    if [ "${CURRENT_REPLICAS}" -eq 3 ]; then
        T_SCALED=$(date +%s%N)
        DRIFT_CONFIRMED=1
        log_warn "Manual drift verified in API server: spec.replicas = 3 (took $(( (T_SCALED - T0) / 1000000 )) ms)"
        break
    fi
    sleep 0.1
done

if [ $DRIFT_CONFIRMED -ne 1 ]; then
    log_err "Failed to confirm drift in API server."
    exit 1
fi

# Step 2: Time Argo CD automated self-heal reconciliation
log_info "Monitoring Argo CD automated reconciliation (selfHeal: true)..."
TIMEOUT_SECONDS=60
REVERTED=0

for i in $(seq 1 $(( TIMEOUT_SECONDS * 5 ))); do
    REPLICAS=$(kubectl get deployment "${DEPLOYMENT}" -n "${NAMESPACE}" -o jsonpath='{.spec.replicas}')
    if [ "$REPLICAS" -eq 1 ]; then
        T_REVERTED=$(date +%s%N)
        DURATION_MS=$(( (T_REVERTED - T_SCALED) / 1000000 ))
        log_pass "Argo CD Self-Healing detected drift and restored desired state!"
        log_pass "True Drift Lifetime: ${DURATION_MS} ms (~$(( DURATION_MS / 1000 )).$(( (DURATION_MS % 1000) / 100 )) seconds)."
        REVERTED=1
        break
    fi
    sleep 0.2
done

if [ $REVERTED -ne 1 ]; then
    log_err "Argo CD did not self-heal within ${TIMEOUT_SECONDS}s"
    exit 1
fi

log_info "Recent Argo CD Application Sync Events:"
kubectl get events -n argocd --field-selector involvedObject.name=sentinel-platform --sort-by=.metadata.creationTimestamp | tail -n 5

log_pass "Self-healing demonstration completed with verified event trail!"
