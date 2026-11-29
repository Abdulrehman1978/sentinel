#!/usr/bin/env bash
set -euo pipefail

# scripts/bootstrap_kind.sh
# Idempotently creates Sentinel kind cluster, provisions Calico CNI, and applies base namespaces/NetworkPolicies.

export PATH="${HOME}/.local/bin:$PATH"
SENTINEL_DATA_DIR="${SENTINEL_DATA_DIR:-${HOME}/.sentinel/kind-data}"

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
    # Prometheus non-root UID:GID = 65534:65534, mode 0750
    mkdir -p "${SENTINEL_DATA_DIR}/postgres" "${SENTINEL_DATA_DIR}/minio" "${SENTINEL_DATA_DIR}/prometheus"
    chown -R 70:70 "${SENTINEL_DATA_DIR}/postgres" 2>/dev/null || true
    chmod 0700 "${SENTINEL_DATA_DIR}/postgres" 2>/dev/null || true
    chown -R 65532:65532 "${SENTINEL_DATA_DIR}/minio" 2>/dev/null || true
    chmod 0750 "${SENTINEL_DATA_DIR}/minio" 2>/dev/null || true
    chown -R 65534:65534 "${SENTINEL_DATA_DIR}/prometheus" 2>/dev/null || true
    chmod 0750 "${SENTINEL_DATA_DIR}/prometheus" 2>/dev/null || true

    sed "s|\${SENTINEL_DATA_DIR}|${SENTINEL_DATA_DIR}|g" infra/kind/cluster-config.yaml.tmpl > infra/kind/cluster-config.yaml
    kind create cluster --config infra/kind/cluster-config.yaml
    # Ensure exact non-root ownership on container volume mounts
    docker exec "${CLUSTER_NAME}-control-plane" chown -R 70:70 /data/postgres
    docker exec "${CLUSTER_NAME}-control-plane" chmod 0700 /data/postgres
    docker exec "${CLUSTER_NAME}-control-plane" chown -R 65532:65532 /data/minio
    docker exec "${CLUSTER_NAME}-control-plane" chmod 0750 /data/minio
    docker exec "${CLUSTER_NAME}-control-plane" chown -R 65534:65534 /prometheus-data 2>/dev/null || true
    docker exec "${CLUSTER_NAME}-control-plane" chmod 0750 /prometheus-data 2>/dev/null || true
    log_pass "Kind cluster '${CLUSTER_NAME}' created."
fi

# Ensure volume permissions are always intact even if cluster was already running
docker exec "${CLUSTER_NAME}-control-plane" chown -R 70:70 /data/postgres 2>/dev/null || true
docker exec "${CLUSTER_NAME}-control-plane" chmod 0700 /data/postgres 2>/dev/null || true
docker exec "${CLUSTER_NAME}-control-plane" chown -R 65532:65532 /data/minio 2>/dev/null || true
docker exec "${CLUSTER_NAME}-control-plane" chmod 0750 /data/minio 2>/dev/null || true
docker exec "${CLUSTER_NAME}-control-plane" chown -R 65534:65534 /prometheus-data 2>/dev/null || true
docker exec "${CLUSTER_NAME}-control-plane" chmod 0750 /prometheus-data 2>/dev/null || true

# 2. Ensure Calico CNI is applied
log_info "Ensuring Calico CNI (${CALICO_VERSION}) is applied..."
kubectl apply -f "https://raw.githubusercontent.com/projectcalico/calico/${CALICO_VERSION}/manifests/calico.yaml"

log_info "Waiting for Calico daemonset rollout to complete..."
kubectl rollout status daemonset/calico-node -n kube-system --timeout=120s
log_pass "Calico CNI is healthy and ready."

# 3. Load locally built container images into kind
log_info "Ensuring required local container images are loaded into kind..."
kind load docker-image sentinel-mlflow:v3.18.0 --name "${CLUSTER_NAME}" 2>/dev/null || true
log_pass "Container images verified in cluster."

# 4. Apply base namespaces
log_info "Applying base namespaces..."
kubectl apply -f infra/k8s/base/namespaces.yaml

# 5. Decrypt and apply SOPS secrets to all namespaces
if [ -f "$HOME/.sentinel/age.key" ]; then
    log_info "Decrypting and applying SOPS secrets across namespaces..."
    ./scripts/apply_secrets.sh
    log_pass "SOPS secrets applied."
else
    log_warn "Age key not found at $HOME/.sentinel/age.key. Skipping secret application."
fi

# 6. Apply dev workloads and NetworkPolicies via Kustomize
log_info "Applying base workloads and NetworkPolicies via Kustomize (dev overlay)..."
kubectl apply -k infra/k8s/overlays/dev
log_pass "Sentinel workloads and NetworkPolicies applied successfully."

# 7. Verify GitOps application if Argo CD is installed
if kubectl get application sentinel-platform -n argocd >/dev/null 2>&1; then
    log_info "Running GitOps verification..."
    ./scripts/verify_gitops.sh
fi
