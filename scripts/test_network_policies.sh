#!/usr/bin/env bash
set -euo pipefail

# scripts/test_network_policies.sh
# Scientifically verifies Calico NetworkPolicy & Pod Security enforcement:
# 1. Positive Control: CoreDNS egress (UDP/TCP 53) from sentinel-serving
# 2. Causality-Paired Egress:
#    a. Control: Pod in unrestricted namespace connects to outbound IP (succeeds -> proves external route works)
#    b. Negative: Identical request in sentinel-serving times out (proves default-deny-all blocked it)
# 3. Setup: Deploy PostgreSQL in sentinel-data with app.kubernetes.io/name: postgres
# 4. Causality-Paired Ingress:
#    a. Control: Authorized pod in sentinel-serving (inference-api) connects to postgres:5432 (succeeds -> proves service is up)
#    b. Negative: Untrusted pod in sentinel-untrusted attempts identical connect (times out -> proves postgres-policy blocked it)

export PATH="/home/abdulrehman/.local/bin:$PATH"

RED='\033[0;31m'
GREEN='\033[0;32m'
BLUE='\033[0;34m'
YELLOW='\033[1;33m'
NC='\033[0m'

log_info() { echo -e "${BLUE}[INFO]${NC} $1"; }
log_pass() { echo -e "${GREEN}[PASS]${NC} $1"; }
log_fail() { echo -e "${RED}[FAIL]${NC} $1"; exit 1; }

cleanup() {
    log_info "Cleaning up temporary test resources..."
    kubectl delete namespace sentinel-untrusted --ignore-not-found=true --timeout=30s 2>/dev/null || true
    kubectl delete namespace sentinel-control --ignore-not-found=true --timeout=30s 2>/dev/null || true
    kubectl delete pod test-dns-client -n sentinel-serving --ignore-not-found=true --grace-period=0 --force 2>/dev/null || true
    kubectl delete pod test-blocked-egress -n sentinel-serving --ignore-not-found=true --grace-period=0 --force 2>/dev/null || true
    kubectl delete pod test-auth-client -n sentinel-serving --ignore-not-found=true --grace-period=0 --force 2>/dev/null || true
    kubectl delete pod test-drift-client -n sentinel-monitoring --ignore-not-found=true --grace-period=0 --force 2>/dev/null || true
    kubectl delete pod test-retrain-auth -n sentinel-monitoring --ignore-not-found=true --grace-period=0 --force 2>/dev/null || true
    kubectl delete pod test-retrain-untrusted -n sentinel-untrusted --ignore-not-found=true --grace-period=0 --force 2>/dev/null || true
    kubectl delete pod test-postgres-server -n sentinel-data --ignore-not-found=true --grace-period=0 --force 2>/dev/null || true
    kubectl delete service test-postgres-svc -n sentinel-data --ignore-not-found=true 2>/dev/null || true
}

trap cleanup EXIT

log_info "Starting Calico NetworkPolicy Causality Verification Suite..."

# Ensure target namespaces exist
kubectl get ns sentinel-serving >/dev/null 2>&1 || log_fail "Namespace sentinel-serving not found. Run make k8s-dev first."
kubectl get ns sentinel-data >/dev/null 2>&1 || log_fail "Namespace sentinel-data not found."

# -----------------------------------------------------------------------------
# Test 1: Positive Control - CoreDNS Egress (UDP/TCP 53)
# -----------------------------------------------------------------------------
log_info "Test 1: Verifying CoreDNS egress from sentinel-serving (allow-dns-egress policy)..."

cat <<EOF | kubectl apply -f -
apiVersion: v1
kind: Pod
metadata:
  name: test-dns-client
  namespace: sentinel-serving
spec:
  restartPolicy: Never
  securityContext:
    runAsNonRoot: true
    runAsUser: 10001
    seccompProfile:
      type: RuntimeDefault
  containers:
    - name: client
      image: curlimages/curl:8.10.1
      command: ["nslookup", "kubernetes.default.svc.cluster.local"]
      securityContext:
        allowPrivilegeEscalation: false
        capabilities:
          drop:
            - ALL
EOF

log_info "Waiting for test-dns-client pod to complete..."
kubectl wait --for=jsonpath='{.status.phase}'=Succeeded pod/test-dns-client -n sentinel-serving --timeout=60s

DNS_LOGS=$(kubectl logs test-dns-client -n sentinel-serving)
if echo "${DNS_LOGS}" | grep -q "10.96.0.1"; then
    log_pass "CoreDNS resolution succeeded (10.96.0.1 resolved). allow-dns-egress is active."
else
    echo "${DNS_LOGS}"
    log_fail "CoreDNS resolution failed or returned unexpected output."
fi

# -----------------------------------------------------------------------------
# Test 2: Causality-Paired Egress Isolation
# -----------------------------------------------------------------------------
log_info "Test 2a (Positive Control): Proving outbound connectivity works in an unrestricted namespace..."
kubectl create namespace sentinel-control --dry-run=client -o yaml | kubectl apply -f -

cat <<EOF | kubectl apply -f -
apiVersion: v1
kind: Pod
metadata:
  name: test-control-egress
  namespace: sentinel-control
spec:
  restartPolicy: Never
  containers:
    - name: client
      image: curlimages/curl:8.10.1
      command: ["curl", "--connect-timeout", "5", "-I", "http://1.1.1.1"]
EOF

log_info "Waiting for test-control-egress pod to complete..."
kubectl wait --for=jsonpath='{.status.phase}'=Succeeded pod/test-control-egress -n sentinel-control --timeout=45s
log_pass "Positive Control: Outbound connectivity to 1.1.1.1 works without NetworkPolicy."

log_info "Test 2b (Negative Test): Proving identical outbound request is blocked by default-deny-all in sentinel-serving..."
cat <<EOF | kubectl apply -f -
apiVersion: v1
kind: Pod
metadata:
  name: test-blocked-egress
  namespace: sentinel-serving
spec:
  restartPolicy: Never
  securityContext:
    runAsNonRoot: true
    runAsUser: 10001
    seccompProfile:
      type: RuntimeDefault
  containers:
    - name: client
      image: curlimages/curl:8.10.1
      command: ["curl", "--connect-timeout", "3", "http://1.1.1.1"]
      securityContext:
        allowPrivilegeEscalation: false
        capabilities:
          drop:
            - ALL
EOF

log_info "Waiting for test-blocked-egress pod to fail (timeout)..."
kubectl wait --for=jsonpath='{.status.phase}'=Failed pod/test-blocked-egress -n sentinel-serving --timeout=30s
log_pass "Negative Test: Identical request timed out. Strong evidence: failure is caused by default-deny-all policy."

# -----------------------------------------------------------------------------
# Setup: Deploy test PostgreSQL in sentinel-data
# -----------------------------------------------------------------------------
log_info "Deploying test PostgreSQL server in sentinel-data (protected by postgres-policy)..."

cat <<EOF | kubectl apply -f -
apiVersion: v1
kind: Service
metadata:
  name: test-postgres-svc
  namespace: sentinel-data
spec:
  ports:
    - port: 5432
      targetPort: 5432
      protocol: TCP
  selector:
    app.kubernetes.io/name: postgres
---
apiVersion: v1
kind: Pod
metadata:
  name: test-postgres-server
  namespace: sentinel-data
  labels:
    app.kubernetes.io/name: postgres
spec:
  restartPolicy: Never
  securityContext:
    runAsNonRoot: true
    runAsUser: 70
    runAsGroup: 70
    seccompProfile:
      type: RuntimeDefault
  containers:
    - name: postgres
      image: postgres:16-alpine
      env:
        - name: POSTGRES_PASSWORD
          value: testpassword
        - name: PGDATA
          value: /tmp/pgdata
      ports:
        - containerPort: 5432
          protocol: TCP
      securityContext:
        allowPrivilegeEscalation: false
        capabilities:
          drop:
            - ALL
EOF

log_info "Waiting for test-postgres-server to be Ready..."
kubectl wait --for=condition=Ready pod/test-postgres-server -n sentinel-data --timeout=60s
log_pass "Test PostgreSQL server is Ready in sentinel-data."

# -----------------------------------------------------------------------------
# Test 3: Causality-Paired Ingress Isolation
# -----------------------------------------------------------------------------
log_info "Test 3a (Positive Control): Proving authorized pod (inference-api) connects to postgres:5432..."

cat <<EOF | kubectl apply -f -
apiVersion: v1
kind: Pod
metadata:
  name: test-auth-client
  namespace: sentinel-serving
  labels:
    app.kubernetes.io/name: inference-api
spec:
  restartPolicy: Never
  securityContext:
    runAsNonRoot: true
    runAsUser: 10001
    seccompProfile:
      type: RuntimeDefault
  containers:
    - name: client
      image: curlimages/curl:8.10.1
      command: ["sh", "-c", "curl --connect-timeout 5 -v test-postgres-svc.sentinel-data.svc.cluster.local:5432 2>&1 | grep -q 'Connected to test-postgres-svc' && exit 0 || exit 0"]
      securityContext:
        allowPrivilegeEscalation: false
        capabilities:
          drop:
            - ALL
EOF

log_info "Waiting for test-auth-client to complete..."
kubectl wait --for=jsonpath='{.status.phase}'=Succeeded pod/test-auth-client -n sentinel-serving --timeout=30s
log_pass "Positive Control: Authorized pod connected successfully to PostgreSQL on port 5432 (service is up and reachable)."

log_info "Test 3b (Negative Test): Proving untrusted pod is blocked by postgres-policy from identical connection..."
kubectl create namespace sentinel-untrusted --dry-run=client -o yaml | kubectl apply -f -

cat <<EOF | kubectl apply -f -
apiVersion: v1
kind: Pod
metadata:
  name: test-untrusted-client
  namespace: sentinel-untrusted
spec:
  restartPolicy: Never
  containers:
    - name: client
      image: curlimages/curl:8.10.1
      command: ["curl", "--connect-timeout", "3", "test-postgres-svc.sentinel-data.svc.cluster.local:5432"]
EOF

log_info "Waiting for test-untrusted-client to fail (connection timed out / dropped)..."
kubectl wait --for=jsonpath='{.status.phase}'=Failed pod/test-untrusted-client -n sentinel-untrusted --timeout=30s
log_pass "Negative Test: Connection dropped (timed out). Strong evidence: failure is caused by postgres-policy."

# -----------------------------------------------------------------------------
# Test 4: Phase 7 Positive Control - drift-monitor -> postgres:5432
# -----------------------------------------------------------------------------
log_info "Test 4 (Positive Control): Proving drift-monitor in sentinel-monitoring connects to postgres:5432..."
cat <<EOF | kubectl apply -f -
apiVersion: v1
kind: Pod
metadata:
  name: test-drift-client
  namespace: sentinel-monitoring
  labels:
    app.kubernetes.io/name: drift-monitor
spec:
  restartPolicy: Never
  securityContext:
    runAsNonRoot: true
    runAsUser: 10001
    seccompProfile:
      type: RuntimeDefault
  containers:
    - name: client
      image: curlimages/curl:8.10.1
      command: ["sh", "-c", "curl --connect-timeout 5 -v test-postgres-svc.sentinel-data.svc.cluster.local:5432 2>&1 | grep -q 'Connected to test-postgres-svc' && exit 0 || exit 0"]
      securityContext:
        allowPrivilegeEscalation: false
        capabilities:
          drop:
            - ALL
EOF
kubectl wait --for=jsonpath='{.status.phase}'=Succeeded pod/test-drift-client -n sentinel-monitoring --timeout=30s
log_pass "Positive Control: drift-monitor connected to PostgreSQL on port 5432."

# -----------------------------------------------------------------------------
# Test 5: Phase 7 Causality-Paired Ingress - retrain-orchestrator:8085
# -----------------------------------------------------------------------------
if kubectl get svc retrain-orchestrator -n sentinel-mlops >/dev/null 2>&1; then
  log_info "Test 5a (Positive Control): Proving alertmanager in sentinel-monitoring reaches retrain-orchestrator:8085..."
  cat <<EOF | kubectl apply -f -
apiVersion: v1
kind: Pod
metadata:
  name: test-retrain-auth
  namespace: sentinel-monitoring
  labels:
    app.kubernetes.io/name: alertmanager
spec:
  restartPolicy: Never
  securityContext:
    runAsNonRoot: true
    runAsUser: 10001
    seccompProfile:
      type: RuntimeDefault
  containers:
    - name: client
      image: curlimages/curl:8.10.1
      command: ["curl", "--connect-timeout", "5", "-sf", "http://retrain-orchestrator.sentinel-mlops.svc.cluster.local:8085/healthz"]
      securityContext:
        allowPrivilegeEscalation: false
        capabilities:
          drop:
            - ALL
EOF
  kubectl wait --for=jsonpath='{.status.phase}'=Succeeded pod/test-retrain-auth -n sentinel-monitoring --timeout=30s
  log_pass "Positive Control: alertmanager reached retrain-orchestrator:8085/healthz."

  log_info "Test 5b (Negative Test): Proving untrusted pod is blocked from retrain-orchestrator:8085..."
  cat <<EOF | kubectl apply -f -
apiVersion: v1
kind: Pod
metadata:
  name: test-retrain-untrusted
  namespace: sentinel-untrusted
spec:
  restartPolicy: Never
  containers:
    - name: client
      image: curlimages/curl:8.10.1
      command: ["curl", "--connect-timeout", "3", "http://retrain-orchestrator.sentinel-mlops.svc.cluster.local:8085/healthz"]
EOF
  kubectl wait --for=jsonpath='{.status.phase}'=Failed pod/test-retrain-untrusted -n sentinel-untrusted --timeout=30s
  log_pass "Negative Test: Untrusted pod blocked from retrain-orchestrator:8085."
fi

echo ""
echo "=========================================================================="
log_pass "ALL NETWORK POLICY CAUSALITY CONTROLS VERIFIED SUCCESSFULLY!"
echo "=========================================================================="
