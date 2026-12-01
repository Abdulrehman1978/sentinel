# ADR 0008: Container Image Distribution & Pull Strategy for Kind Cluster

## Context
In Phase 3, the CI pipeline was established to build, scan, and push immutable container images tagged by Git commit SHA to GitHub Container Registry (`ghcr.io/abdulrehman1978/sentinel-inference-api:<sha>`).
In Phase 4, a local Kubernetes cluster (kind) must pull and run these images under GitOps management via Argo CD.

When pulling container images from GHCR into kind, three architectural options exist:
1. **Option A: `kind load docker-image` (Local side-loading)**:
   The operator builds or pulls the image locally via Docker and executes `kind load docker-image ... --name sentinel`.
2. **Option B: Kubernetes `imagePullSecrets`**:
   Create a `kubernetes.io/dockerconfigjson` Secret in `sentinel-serving` containing a personal access token (PAT) with `read:packages` scope.
3. **Option C: Public Package Visibility on GHCR**:
   Configure the GHCR container package visibility to Public, allowing unauthenticated image pulls (`imagePullPolicy: IfNotPresent`).

## Decision
We adopt **Option C (Public Package Visibility on GHCR)** as the primary distribution strategy, with **Option A (`kind load`)** preserved strictly as an offline/dev shortcut.

> [!NOTE]
> **Dev Shortcut for Private/Unpublished GHCR Packages (`sentinel-alert-logger`, `sentinel-training`):**
> When a GHCR package is not yet publicly pullable (returning `401 Unauthorized` to kubelet), load the locally built or pulled image directly into the kind node via `kind load docker-image ghcr.io/abdulrehman1978/<service>:<sha> --name sentinel`. Because `imagePullPolicy: IfNotPresent` only resolves tags already present in the node's containerd store, **this dev shortcut requires re-running `kind load docker-image` after every CI `[skip ci]` tag bump** until all GHCR packages are confirmed publicly pullable.

## Plain-English Explanation
If kind relies on `kind load`, the GitOps self-healing loop breaks: when CI commits a new image tag to Git and Argo CD syncs the cluster, kind cannot fetch the new image because nobody ran `kind load` for that new commit, resulting in `ImagePullBackOff`. By setting the container image package to Public on GHCR, kind's containerd runtime pulls newly tagged images directly from the registry without authentication tokens.

## Consequences
### Positive
- True GitOps: Argo CD can deploy any commit tag pushed by CI without local operator manual image loading.
- Zero secret management overhead for image pulling: no expiring registry tokens or PATs stored in Kubernetes.
- Fully reproducible for interviews and fresh clones: any machine running `make up` pulls the verified CI images.

### Negative / Trade-offs
- The container image layers are publicly readable (contains application code and open-source dependencies; zero credentials or data are compiled into the image).
