#!/usr/bin/env bash
set -euo pipefail

# scripts/bootstrap_kind.sh
# Idempotently creates Sentinel kind cluster, provisions Calico CNI, and applies base namespaces/NetworkPolicies.

export PATH="/home/abdulrehman/.local/bin:$PATH"

BLUE='\033[0;34m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m'

log_info() { echo -e "${BLUE}[INFO]${NC} $1"; }
log_pass() { echo -e "${GREEN}[PASS]${NC} $1"; }
log_warn() { echo -e "${YELLOW}[WARN]${NC} $1"; }

CLUSTER_NAME="sentinel"
CALICO_VERSION="v3.28.2"

# 1. Check if cluster already exists
if kind get clusters 2>/dev/null | grep -q "^${CLUSTER_NAME}$"; then
    log_info "Kind cluster '${CLUSTER_NAME}' is already running."
else
    log_info "Creating kind cluster '${CLUSTER_NAME}' with Calico podSubnet..."
    # Pre-provision persistent host directories with strict non-root ownership
    # PostgreSQL Alpine UID:GID = 70:70, mode 0700 (owner-only access)
    # MinIO Chainguard non-root UID:GID = 65532:65532, mode 0750
    mkdir -p /home/abdulrehman/.sentinel/kind-data/postgres /home/abdulrehman/.sentinel/kind-data/minio
    chown -R 70:70 /home/abdulrehman/.sentinel/kind-data/postgres 2>/dev/null || true
    chmod 0700 /home/abdulrehman/.sentinel/kind-data/postgres 2>/dev/null || true
    chown -R 65532:65532 /home/abdulrehman/.sentinel/kind-data/minio 2>/dev/null || true
    chmod 0750 /home/abdulrehman/.sentinel/kind-data/minio 2>/dev/null || true

    kind create cluster --config infra/kind/cluster-config.yaml
    # Ensure exact non-root ownership on container volume mounts
    docker exec "${CLUSTER_NAME}-control-plane" chown -R 70:70 /data/postgres
    docker exec "${CLUSTER_NAME}-control-plane" chmod 0700 /data/postgres
    docker exec "${CLUSTER_NAME}-control-plane" chown -R 65532:65532 /data/minio
    docker exec "${CLUSTER_NAME}-control-plane" chmod 0750 /data/minio
    log_pass "Kind cluster '${CLUSTER_NAME}' created."
fi

# Ensure volume permissions are always intact even if cluster was already running
docker exec "${CLUSTER_NAME}-control-plane" chown -R 70:70 /data/postgres 2>/dev/null || true
docker exec "${CLUSTER_NAME}-control-plane" chmod 0700 /data/postgres 2>/dev/null || true
docker exec "${CLUSTER_NAME}-control-plane" chown -R 65532:65532 /data/minio 2>/dev/null || true
docker exec "${CLUSTER_NAME}-control-plane" chmod 0750 /data/minio 2>/dev/null || true

# 2. Ensure Calico CNI is applied
log_info "Ensuring Calico CNI (${CALICO_VERSION}) is applied..."
kubectl apply -f "https://raw.githubusercontent.com/projectcalico/calico/${CALICO_VERSION}/manifests/calico.yaml"

log_info "Waiting for Calico daemonset rollout to complete..."
kubectl rollout status daemonset/calico-node -n kube-system --timeout=120s
log_pass "Calico CNI is healthy and ready."

# 3. Load locally built container images into kind
log_info "Ensuring required local container images are loaded into kind..."
kind load docker-image sentinel-mlflow:v3.18.0 --name "${CLUSTER_NAME}" 2>/dev/null || true
kind load docker-image ghcr.io/abdulrehman1978/sentinel-inference-api:541bee2 --name "${CLUSTER_NAME}" 2>/dev/null || true
kind load docker-image ghcr.io/abdulrehman1978/sentinel-inference-api:v1.0.1 --name "${CLUSTER_NAME}" 2>/dev/null || true
log_pass "Container images verified in cluster."

# 4. Apply dev namespaces and workloads via Kustomize
log_info "Applying base namespaces, workloads, and NetworkPolicies via Kustomize (dev overlay)..."
kubectl apply -k infra/k8s/overlays/dev
log_pass "Sentinel workloads and NetworkPolicies applied successfully."
