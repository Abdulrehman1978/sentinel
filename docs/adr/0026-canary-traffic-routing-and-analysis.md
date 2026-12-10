# ADR 0026: Canary Traffic Routing (Traefik) and Per-ReplicaSet Analysis

## Status
Accepted. GitOps activation and chart pins are implemented in Phase 8.2; live resource measurement and rollout runs remain pending.

## Context
Phase 8 needs a 5% → 25% → 50% → 100% canary for inference-api with automatic analysis and rollback (AGENTS.md
§10.3), on a laptop whose idle cluster is 4.12 GiB against a 4.5 GiB gate (ADR-0004). Two questions:
1. **How is traffic split?** Without a traffic router, Argo Rollouts splits by replica count, so 5% would need
   about 20 pods.
2. **How does analysis tell the canary from the stable version?** Prometheus scraped inference-api through its
   Service address, which reaches one random pod per scrape. With two pods, their counters would interleave in
   one series and `rate()` would be wrong.

## Options Considered (traffic)
| Option | 5% with one canary pod | Extra memory | Notes |
|---|---|---|---|
| Replica-based | No (~20 pods) | +1 pod per step | Too much memory; steps would be 25/50/100 only |
| **Traefik (chosen)** | Yes, weighted `TraefikService` | ~60–100 MiB | Native Argo Rollouts provider; Traefik v3 uses API group `traefik.io` |
| Gateway API plugin (Envoy Gateway) | Yes | Higher | More components |
| ingress-nginx | Yes | Low | Retired upstream (Kubernetes, Nov 2025); not adopted now |

## Decision
### Workload
- A `Rollout` with **`workloadRef`** to the existing `inference-api` Deployment (`scaleDown: progressively`).
  The Deployment stays the single source of the pod template, so the image tag (dev overlay) and the hashed
  `inference-model-release` ConfigMap (ADR-0027) keep working with no kustomize CRD configuration.
- Argo CD must ignore the Deployment's `spec.replicas` once the Rollout scales it down (`ignoreDifferences`,
  added in 8.2).

### Traffic
- `inference-api-stable` / `inference-api-canary` Services; a weighted `TraefikService` with no weights in Git
  (Argo Rollouts owns them, so Argo CD shows no drift); an `IngressRoute` on Traefik's `web` entrypoint.
- The traffic simulator calls Traefik (`http://traefik.traefik.svc.cluster.local`), so the weights apply to real
  traffic. Calls straight to the old `inference-api` Service would bypass the split.
- New NetworkPolicies: Traefik → inference-api pods (8000), simulator → Traefik (8000), Argo Rollouts →
  Prometheus (9090).

### Analysis (AnalysisTemplate `inference-canary-health`)
- Prometheus now discovers **inference-api pods** (`kubernetes_sd_configs: role: pod`) and keeps
  `rollouts_pod_template_hash`. Queries compare canary-hash with stable-hash, so they work whatever changed (model
  version or image). This also fixes the interleaving bug for any setup with more than one pod.
- Metrics, run after each pause at 5%, 25% and 50%:
  1. `min-canary-traffic`: ≥ 100 canary predictions in 5 min, otherwise **inconclusive (pause)**
  2. `canary-error-rate` < 1%
  3. `canary-p95-latency` < 100 ms (docs/SLOs.md); catches the `slow` bad model
  4. `score-mean-shift` < 0.10 (canary vs stable mean score)
  5. `high-score-share-shift` < 0.05 (share of scores > 0.9, canary vs stable)
  6. `canary-model-loaded` = 1

  4 and 5 catch the `shuffled` bad model, which never errors but scores wrongly.
- **No data is never a pass.** Conditions check `len(result) > 0 && !isNaN(result[0])`. With no data, neither
  condition matches and the run is inconclusive, so the Rollout pauses.
- Score-sanity thresholds are **initial values**. Phase 8.6 calibrates them against good-model runs and records
  the measured spread.

### Rollout of this change
The manifests live in a kustomize **component** (`infra/k8s/components/progressive-delivery`) built by the
`dev-progressive` overlay. The Sentinel Argo CD Application syncs that overlay together with pinned Argo Rollouts
and Traefik Helm sources. Argo Rollouts chart `2.43.12` installs app `v1.10.2` and its CRDs; Traefik chart
`43.1.0` installs app `v3.8.0` and its CRDs. Both controllers target separately labeled namespaces, use one
replica each, and have bounded resources. Argo CD ignores the Deployment replica field Rollouts owns through
`workloadRef`. The initial live sync and resource measurement still need to be performed on a healthy cluster.
The per-pod Prometheus discovery applies now, since it is correct for a plain Deployment too.

## Plain-English Explanation
Traefik sits in front of the model API like a traffic light. Argo Rollouts tells it "send 5% to the new pods",
then asks Prometheus questions about only those new pods: are they erroring, are they slow, and do their fraud
scores look like the old model's? If any answer is bad, Argo Rollouts sends all traffic back to the old pods and
removes the new ones. If there isn't enough traffic to answer, it waits instead of guessing. For Prometheus to
answer "only the new pods", it now looks at each pod separately instead of through the shared Service address.

## Consequences
### Positive
- Real 5% steps with one canary pod; ~60–100 MiB for Traefik instead of ~20 pods.
- Per-pod metrics fix a latent counter-interleaving bug.
- Analysis compares like with like (canary vs stable, same traffic, same window).

### Negative / Trade-offs
- Another component (Traefik) to run, secure and upgrade.
- At 5% the canary needs about 7 req/s overall to reach 100 samples in 5 min; evidence runs must raise the
  simulator rate (`/v1/stream/start {"rps": 10}`).
- Clients calling the old `inference-api` Service directly bypass the split; only Traefik-routed traffic is
  canaried.
- `isNaN`/`len` in success conditions and the exact Traefik CRD fields must be confirmed against the pinned
  versions on the cluster in 8.2/8.6.
