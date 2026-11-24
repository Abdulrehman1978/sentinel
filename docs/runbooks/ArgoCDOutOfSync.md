# Runbook: ArgoCDOutOfSync

**Alert:** `ArgoCDOutOfSync`
**Severity:** Warning
**Trigger:** An Argo CD application has been out-of-sync for > 5 minutes

---

## What this alert means

An Argo CD application's live state does not match the desired state in Git. Argo CD
has not been able to reconcile the application to the desired manifests.

**Alert expression:**
```yaml
- alert: ArgoCDOutOfSync
  expr: argocd_app_info{sync_status!="Synced"} == 1
  for: 5m
  labels:
    severity: warning
  annotations:
    summary: "Argo CD application {{ $labels.name }} is OutOfSync"
    description: "Application {{ $labels.name }} has sync_status={{ $labels.sync_status }} for >5m"
    runbook: "https://github.com/Abdulrehman1978/sentinel/blob/main/docs/runbooks/ArgoCDOutOfSync.md"
```

> [!NOTE]
> The 5-minute `for` clause prevents alert flapping during normal sync cycles
> (which complete in 1.1–1.8 seconds for Sentinel applications, as measured in Phase 4).

---

## Immediate response

1. **Identify the out-of-sync application:**
   ```bash
   kubectl get applications -n argocd
   # Look for SYNC STATUS != Synced
   ```

2. **Get sync details:**
   ```bash
   kubectl describe application -n argocd sentinel-platform
   # Look for: Sync Status, Health Status, Conditions, Last Sync Result
   ```

3. **Check via Argo CD UI (if port-forwarded):**
   ```bash
   kubectl port-forward svc/argocd-server -n argocd 8080:443
   # Visit https://localhost:8080
   ```

---

## Common causes

### 1. Git branch mismatch (historical issue)

**Root cause:** After PR #22 was merged and its feature branch deleted, Argo CD's
`spec.source.targetRevision` was still set to the deleted branch, causing a
`ComparisonError: revision not found`.

**Prevention:** `make verify-gitops` enforces `targetRevision == main`.
Run it immediately when this alert fires:
```bash
make verify-gitops
```

**Fix if the target revision is wrong:**
```bash
kubectl patch application sentinel-platform -n argocd \
  --type=json \
  -p='[{"op":"replace","path":"/spec/source/targetRevision","value":"main"}]'
```

### 2. Invalid manifest in Git

A recent commit pushed a manifest with YAML syntax errors or invalid Kubernetes API fields.

**Diagnosis:**
```bash
# Check what Argo CD is trying to apply
kubectl get application sentinel-platform -n argocd -o jsonpath='{.status.conditions}'
# Or look at Argo CD controller logs
kubectl logs -n argocd -l app.kubernetes.io/name=argocd-application-controller --tail=50
```

**Fix:** Revert the offending commit via PR (do NOT direct-push to main).

### 3. Argo CD self-heal disabled / auto-sync off

```bash
kubectl get application sentinel-platform -n argocd -o jsonpath='{.spec.syncPolicy}'
```

If `automated` is missing, re-enable auto-sync:
```bash
kubectl patch application sentinel-platform -n argocd \
  --type=merge \
  -p='{"spec":{"syncPolicy":{"automated":{"prune":true,"selfHeal":true}}}}'
```

### 4. Kubernetes API server admission webhook rejection

A manifest passes Argo CD's validation but is rejected by a webhook (e.g., PSA, OPA).
Check Argo CD sync operation details:
```bash
kubectl get application sentinel-platform -n argocd -o jsonpath='{.status.operationState.message}'
```

---

## Mitigation

| Cause | Fix |
|---|---|
| Wrong `targetRevision` | Patch to `main`; run `make verify-gitops` |
| Invalid YAML in Git | Revert commit via PR |
| Auto-sync disabled | Re-enable `automated.selfHeal` via patch |
| Admission webhook rejection | Fix the manifest in a PR; check PSA policy |
| Cluster connectivity issue | Check API server health; `kubectl cluster-info` |

---

## Recovery verification

```bash
make verify-gitops
# Should report: targetRevision=main, Synced, Healthy
```

---

## References

- [ADR-0013](../adr/0013-gitops-delivery-and-memory-governance-with-trimmed-argo-cd.md) — GitOps delivery architecture
- Phase 4 postmortem: invalidated self-heal claim (documented in `docs/KNOWN_LIMITATIONS.md`)
