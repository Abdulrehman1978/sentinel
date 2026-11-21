#!/usr/bin/env bash
set -euo pipefail

export PATH="/home/abdulrehman/.local/bin:$PATH"

BLUE='\033[0;34m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
RED='\033[0;31m'
NC='\033[0m'

log_info() { echo -e "${BLUE}[INFO]${NC} $1"; }
log_pass() { echo -e "${GREEN}[PASS]${NC} $1"; }
log_warn() { echo -e "${YELLOW}[WARN]${NC} $1"; }
log_err()  { echo -e "${RED}[ERROR]${NC} $1"; }

# 1. Ensure namespace argocd exists
log_info "Ensuring 'argocd' namespace exists..."
kubectl create namespace argocd --dry-run=client -o yaml | kubectl apply -f -

# 2. Inject age secret for SOPS decryption
if [ -f "$HOME/.sentinel/age.key" ]; then
    log_info "Injecting SOPS age key into argocd namespace..."
    kubectl create secret generic helm-secrets-age-key \
        --namespace=argocd \
        --from-file=key.txt="$HOME/.sentinel/age.key" \
        --dry-run=client -o yaml | kubectl apply -f -
    log_pass "SOPS age key secret configured."
else
    log_warn "Age key not found at $HOME/.sentinel/age.key"
fi

# 3. Inject read-only Git repo credential secret
if [ -f "$HOME/.sentinel/github_token.txt" ]; then
    log_info "Injecting GitHub read-only repository credentials into argocd namespace..."
    TOKEN=$(cat "$HOME/.sentinel/github_token.txt" | tr -d '\r\n')
    kubectl create secret generic repo-sentinel \
        --namespace=argocd \
        --type=Opaque \
        --from-literal=type=git \
        --from-literal=url=https://github.com/Abdulrehman1978/sentinel.git \
        --from-literal=password="$TOKEN" \
        --from-literal=username="Abdulrehman1978" \
        --dry-run=client -o yaml | \
    kubectl label --local -f - argocd.argoproj.io/secret-type=repository -o yaml | \
    kubectl apply -f -
    log_pass "GitHub repository credentials secret configured."
else
    log_warn "GitHub token not found at $HOME/.sentinel/github_token.txt."
fi

# 4. Apply trimmed Argo CD manifests using server-side apply
log_info "Applying trimmed Argo CD manifests (Dex and Notifications scaled to 0)..."
kubectl apply --server-side --force-conflicts -k infra/k8s/argocd

# 5. Wait for core Argo CD services to become Ready
log_info "Waiting for core Argo CD services to be Ready..."
kubectl wait --for=condition=Ready pod -l app.kubernetes.io/name=argocd-redis -n argocd --timeout=120s
kubectl wait --for=condition=Ready pod -l app.kubernetes.io/name=argocd-repo-server -n argocd --timeout=180s
kubectl wait --for=condition=Ready pod -l app.kubernetes.io/name=argocd-server -n argocd --timeout=180s
kubectl wait --for=condition=Ready pod -l app.kubernetes.io/name=argocd-application-controller -n argocd --timeout=180s

log_pass "Core Argo CD components are healthy and ready."

# 6. Apply Sentinel Platform Application
log_info "Registering Sentinel Platform GitOps Application in Argo CD..."
kubectl apply -f infra/argocd/sentinel-platform.yaml
log_pass "Sentinel Platform Application applied."
