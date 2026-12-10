# Phase 8 Learning Notes: Progressive Delivery and Auto-Rollback

## What this phase adds

Sentinel's inference Deployment is now managed by an Argo Rollouts `Rollout` through its `workloadRef`. The existing Deployment remains the source of the pod template and immutable image tag; a generated ConfigMap carries `SENTINEL_MODEL_VERSION`. Updating that value creates a new template revision while the stable ReplicaSet continues serving.

The Argo CD Application brings up the `dev-progressive` Kustomize overlay alongside pinned Argo Rollouts and Traefik Helm charts. Argo Rollouts installs its own CRDs; Traefik installs the routing CRDs. Argo CD applies CRDs before custom resources and ignores the Deployment replica count that the Rollout controls. Each controller runs in a labeled namespace with one replica and bounded CPU and memory requests/limits. The charts and versions are recorded in `docs/VERSIONS.md`.

Traefik's `TraefikService` splits traffic between stable and canary Services at 5%, 25%, 50%, and 100%. Argo Rollouts advances only when its AnalysisTemplate passes. The checks compare canary sample count, error rate, p95 latency, score distribution, model-load status, and feature range. Too little traffic remains inconclusive and cannot promote a model.

The release helper opens a narrowly guarded PR for the model-version file. CI verifies the release, the auto-merge workflow checks the exact file and content, and Argo CD applies the merged desired state. If an analysis fails, Rollouts restores stable traffic; the release helper can then open a revert PR to bring Git back in sync.

## Why this matters

- **Immutable versions** make a rollout reproducible. An alias such as `champion` can move without changing a pod template.
- **Traffic weights** let one canary pod receive a small slice without requiring many replicas.
- **Multiple analysis signals** catch infrastructure failures and silent model behavior shifts.
- **GitOps rollback reconciliation** prevents Argo CD from reapplying a rejected candidate after the controller has restored stable traffic.
- **Evidence files** preserve raw Rollout status, AnalysisRuns, events, and route weights. Rollback duration is measured from a failed AnalysisRun's completion to the first observed stable=100/canary=0 route; the polling interval bounds that observation.

## Five likely interview questions

1. **Why use a pinned version and not the `champion` alias?**  The alias is mutable. The numeric version is immutable and changes the pod template, giving Rollouts a specific candidate revision to evaluate.
2. **How can one canary pod receive 5% of requests?**  Traefik splits traffic by weight across stable and canary Services, independently of replica ratios.
3. **Why does the analysis include score distribution as well as HTTP errors?**  A broken model can return valid responses while producing systematically different scores; distribution checks catch that silent regression.
4. **What happens if there are too few candidate requests?**  The analysis stays inconclusive and does not promote. Evidence is insufficient, so traffic generation or observation must continue.
5. **How do runtime rollback and Git reconciliation differ?**  Rollouts changes traffic back to the stable Service immediately. A revert PR updates Git afterward so Argo CD's desired version matches what is serving.

## Acceptance status

The manifests and automation are implemented and statically validated. Phase 8 is not accepted until the GitOps sync is healthy, actual resource use is measured, a good candidate promotes, bad candidates roll back, rollback duration is recorded, and Grafana screenshots plus raw JSON are saved under `results/rollouts/`. See the run procedure in that directory. No measured result is claimed here.
