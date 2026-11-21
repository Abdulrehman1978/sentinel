# ADR 0011: Environment Overlay Architecture — Dev and Staging

## Context
`AGENTS.md` Section 6 specifies multi-environment progression (`dev` and `staging`) for Kubernetes workloads. In local kind environments, resources are constrained (~10 GB WSL RAM). We need a clear environment structure that allows developers to run a lightweight local/dev environment while preserving staging configurations for pre-release validation.

## Decision
We organize Kustomize into:
1. `infra/k8s/base/`: Common manifests (namespaces, core deployments, services, network policies, service accounts).
2. `infra/k8s/overlays/dev/`: Optimized for local workstation execution:
   - Single-node replica counts (`replicas: 1`).
   - Conservative resource requests (Inference API: 100m CPU, 192Mi RAM).
   - Local storage PVCs using hostPath mounts.
3. `infra/k8s/overlays/staging/`: High-fidelity pre-production testing:
   - Multiple replicas (`replicas: 2`) to test rolling updates and pod anti-affinity.
   - Production-matched resource limits and strict pod disruption budgets.
   - Prepared for Progressive Delivery with Argo Rollouts in Phase 5.

## Plain-English Explanation
We avoid duplicating Kubernetes YAML by having a single source of truth in `base/`. The `dev` overlay runs minimal replicas with low memory limits so the entire platform comfortably fits in 10 GB of RAM. The `staging` overlay scales out replicas and enforces strict multi-pod policies to prove that rolling deployments and high-availability controls work before touching production.

## Consequences
### Positive
- Prevents drift: All shared container configurations live in `base/`.
- Developer laptop friendly: `dev` overlay guarantees low memory usage.
- Staging parity: `staging` overlay tests multi-replica concurrency.

### Negative / Trade-offs
- Maintaining two overlay folders requires keeping patch selectors synchronized when changing base metadata.
