# ADR 0013: GitOps Delivery and Memory Governance with Trimmed Argo CD

## Context
In Phase 4 Checkpoint (b), Sentinel transitions workload delivery from manual `kubectl apply` commands to declarative, automated GitOps reconciliation using Argo CD.

However, operating Argo CD inside a developer laptop environment under WSL2 imposes a strict constraint:
- **Total WSL2 Memory Budget**: ~10 GB RAM.
- **Pre-existing Workloads**: Kubernetes control plane, etcd, Calico CNI, PostgreSQL, MinIO, MLflow Tracking Server, and Inference API.
- **Default Argo CD Footprint**: Standard upstream Argo CD installs 7 distinct services (`argocd-server`, `argocd-repo-server`, `argocd-application-controller`, `argocd-applicationset-controller`, `argocd-redis`, `argocd-dex-server`, and `argocd-notifications-controller`), consuming ~800 MB to 1.2 GB of resident memory.

Furthermore, Argo CD must manage resources in a private GitHub repository without storing plaintext credentials in Git, and deploy workloads declaratively via Kustomize overlays.

## Decision
1. **Trimmed Argo CD Architecture**:
   Sentinel trims upstream Argo CD (`v3.6.2`) to only the core components strictly necessary for local GitOps delivery:
   - `argocd-dex-server`: Scaled to 0 replicas (SAML/OIDC SSO is unnecessary for local developer clusters; built-in admin authentication is used).
   - `argocd-notifications-controller`: Scaled to 0 replicas (webhook and Slack alert notifications are handled in Phase 6/7 by Alertmanager, not Argo CD).
   - `argocd-server`: Configured with `server.insecure: "true"` behind Kind NodePort `30443` (mapped to `127.0.0.1:8080`), avoiding TLS re-encryption overhead.
   - Resource limits are strictly enforced on all running Argo CD pods (`requests.memory: 64Mi-128Mi`, `limits.memory: 256Mi-512Mi`).
   Total Argo CD memory footprint is reduced to ~380 MB.

2. **Server-Side Apply for Large CRDs**:
   Argo CD Custom Resource Definitions (CRDs) exceed Kubernetes' 262,144-byte annotation limit for client-side `kubectl.kubernetes.io/last-applied-configuration`. All Argo CD manifests are deployed using `kubectl apply --server-side --force-conflicts -k infra/k8s/argocd`.

3. **Repository Credential Injection via Secret**:
   To authenticate against the private GitHub repository (`https://github.com/Abdulrehman1978/sentinel.git`), repository credentials are read from a local uncommitted token file (`~/.sentinel/github_token.txt`, mode `0600`) and injected into namespace `argocd` as an opaque secret labeled `argocd.argoproj.io/secret-type: repository`.
   - The username is explicitly set to `x-access-token` (required by GitHub for OAuth web flow tokens).
   - UTF-8 BOM headers are stripped to prevent HTTP Basic Authentication parsing failures.

4. **Self-Healing GitOps Application**:
   An Argo CD Application (`sentinel-platform`) tracks the repository path `infra/k8s/overlays/dev` with automated pruning and self-healing enabled. Any manual drift on cluster resources is automatically overwritten to match the committed Git source of truth.

## Plain-English Explanation
Argo CD can easily consume over 1 GB of memory out of the box because it comes with built-in Single Sign-On (Dex) and chat notifications. For a local platform on a laptop with 10 GB of RAM, running these unneeded components is wasteful. We scale Dex and notifications to zero, cutting Argo CD's memory consumption in half to ~380 MB. We then teach Argo CD how to securely pull from our private GitHub repository using an isolated Kubernetes secret so that our deployments stay in continuous sync with Git without putting access tokens in our source code.

## Consequences
### Positive
- Strict memory efficiency: Saves ~400 MB of RAM, keeping full-stack cluster memory usage below 3.0 GB (30.8% of WSL budget).
- Declarative continuous reconciliation: Deployments, Services, PVCs, and NetworkPolicies are maintained in a `Synced` and `Healthy` state automatically.
- No secrets in Git: GitHub access tokens and age private keys are injected at bootstrap and never committed.

### Negative / Trade-offs
- No SSO login: Web UI access requires the initial admin secret password rather than an identity provider.
- NodePort mapping: In Kind, Argo CD server is exposed via NodePort 30443 rather than an Ingress controller (avoiding extra ingress controller memory consumption).
