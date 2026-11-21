# Sentinel Platform — Learning Notes: Phase 4 (Kubernetes, Network Security, GitOps & Workloads)

## 1. Concepts Used & Why They Matter

### Kind & Calico CNI
- **What it is:** Kubernetes in Docker (Kind) creates local Kubernetes clusters running each node as a container. Standard Kind clusters use `kindnetd`, a minimal CNI that does not implement the Kubernetes `NetworkPolicy` API. We replace `kindnetd` with Project Calico (`v3.28.2`).
- **Why it matters:** In production multi-tenant or regulated environments (such as financial fraud detection), pod-to-pod network isolation is mandatory. Without an advanced CNI with network policy enforcement (like Calico or Cilium), all `NetworkPolicy` objects are silently ignored. Calico enforces policies at the Linux kernel level via iptables and routing rules.

### Pod Security Standards (PSA) — Restricted vs. Baseline
- **What it is:** Kubernetes built-in admission controller replacing deprecated PodSecurityPolicies. It has three levels: `privileged`, `baseline`, and `restricted`.
- **Why it matters:** The `restricted` profile enforces strict hardening: `runAsNonRoot: true`, dropping all Linux capabilities (`capabilities.drop: ["ALL"]`), disallowing privilege escalation (`allowPrivilegeEscalation: false`), requiring a runtime default seccomp profile, and forbidding direct `hostPath` volume mounts in pod specs. We enforce `restricted` on `sentinel-serving` and `sentinel-data`.

### Decoupled Storage Architecture (PV/PVC vs. HostPath)
- **What it is:** Decoupling cluster-level storage (`PersistentVolume`) from namespace-level requests (`PersistentVolumeClaim`).
- **Why it matters:** Direct `hostPath` in a pod specification is strictly forbidden under `restricted` PSA because a container could mount arbitrary node paths (such as `/etc` or `/var/run/docker.sock`). By creating cluster-scoped `PersistentVolume`s mounted via `PersistentVolumeClaim`s, workloads run under 100% compliance with `enforce: restricted` while preserving state across cluster recreations.

### Rootless Volume Ownership in Alpine / Chainguard
- **What it is:** Pre-assigning ownership of host mount directories to target non-root container UIDs (`70:70` for PostgreSQL Alpine, `65532:65532` for Chainguard MinIO).
- **Why it matters:** In Kubernetes, `fsGroup` only functions on cloud volume plugins (EBS, PD, AzureDisk) and is ignored on `hostPath`. World-writable permissions (`chmod 0777`) create critical security vulnerabilities. By chowning host directories to the exact non-root UID in the bootstrap script, container entrypoints skip their default root-only chown steps and run safely without root privileges.

### Trimmed GitOps with Argo CD
- **What it is:** Deploying Argo CD with memory-heavy components (Dex SSO, Notifications) scaled to 0 replicas and using `kubectl apply --server-side` for CRDs exceeding 262 KB.
- **Why it matters:** Running an enterprise GitOps controller on a developer machine with 10 GB of RAM requires careful resource governance. Trimming Argo CD reduces its resident memory from >1 GB to ~380 MB while maintaining full continuous reconciliation, self-healing, and drift detection.

---

## 2. 5 Likely Interview Questions & Defensible Answers

### Q1: Why did you replace Kind's default CNI with Calico, and how did you prove NetworkPolicies actually work?
> **Answer:**
> Kind ships with `kindnetd`, which only handles basic IP assignment and routing; it does not implement the NetworkPolicy controller, meaning all `NetworkPolicy` manifests are silently ignored. We installed Project Calico (`v3.28.2`) so iptables filtering rules are actively enforced inside the Linux network namespaces.
> To prove enforcement empirically (rather than assuming it works), we wrote an automated causality test suite (`scripts/test_network_policies.sh`). For every policy, we run a positive control (verifying traffic succeeds in an unrestricted control namespace) and an identical negative test (verifying the same traffic is dropped or timed out in the protected namespace). This proves causality: the connection drop is mathematically caused by the Calico policy, not a dead service or network partition.

### Q2: Why can't you just set `fsGroup: 70` in your PostgreSQL Pod spec when mounting a local directory in Kind?
> **Answer:**
> According to Kubernetes volume specifications, `spec.securityContext.fsGroup` only applies to volume plugins that natively support ownership modification (e.g., AWS EBS, GCE PersistentDisk, Ceph). `hostPath` volumes explicitly ignore `fsGroup` because the Kubernetes volume manager does not recursively chown host filesystems.
> Furthermore, setting `chmod 0777` on the host directory is a security anti-pattern that violates least privilege. Instead, we pre-chown the host directory to `UID:GID 70:70` (mode `0700`) during cluster bootstrap. When the `postgres:16-alpine` container starts with `runAsNonRoot: true` and `runAsUser: 70`, its entrypoint sees that `$PGDATA` is already owned by user 70, skips its root-only `chown` routine, and initializes cleanly under the `restricted` Pod Security Standard.

### Q3: Why does `restricted` Pod Security Admission reject pods that declare a `hostPath` volume, and how did you solve it?
> **Answer:**
> The `restricted` Pod Security Standard forbids direct `hostPath` volume mounts in pod manifests because arbitrary host path mounting allows container breakout and host filesystem tampering. However, `restricted` PSA permits `persistentVolumeClaim` volume types.
> We solved this by decoupling the storage definition: the cluster administrator defines a cluster-scoped `PersistentVolume` (`postgres-pv`, `minio-pv`) that references the node mount point, and the application pod declares a namespace-scoped `PersistentVolumeClaim` (`postgres-pvc`, `minio-pvc`). The pod spec only references the PVC, satisfying `enforce: restricted` while preserving local data persistence.

### Q4: When deploying MLflow 3.x in Kubernetes, why did the container get OOMKilled at 1.5 GB RAM, and how did you diagnose and fix it?
> **Answer:**
> We diagnosed the termination by analyzing `dmesg` and cgroup memory events. We noticed that rather than running as a single process, the container had spawned 11 concurrent Python processes. In MLflow 3.x, `mlflow server` enables a background Huey task runner by default (`MLFLOW_SERVER_ENABLE_JOB_EXECUTION: "true"`), which forks multiple Huey consumer processes (`-w 10`, `-w 5`, `-w 2`) for asynchronous model evaluations and trace rollups. Additionally, Gunicorn/Uvicorn defaults to `(2 * CPU) + 1` workers, which on multi-core developer laptops forks 9 HTTP workers.
> Together, these processes pushed resident memory past 1.5 GB. Because Sentinel executes model training and evaluation externally via pipelines, we set `MLFLOW_SERVER_ENABLE_JOB_EXECUTION: "false"` and pinned `--workers 1`. This collapsed the process count from 11 down to 2, reducing baseline memory consumption by over 80% to a stable ~250 MB RSS.

### Q5: How does your GitOps setup handle secret management without committing plaintext credentials to Git?
> **Answer:**
> We implement a zero-plaintext-in-git policy. For application secrets (database passwords, S3 credentials), we use Mozilla SOPS with `age` encryption. Developers encrypt sensitive YAML files against an age public recipient key (`age1...`), committing only the ciphertext `.sops.yaml` to Git. The private age key (`~/.sentinel/age.key`, mode `0600`) is injected exclusively into the `argocd` namespace as a Kubernetes secret (`helm-secrets-age-key`) during bootstrap.
> For private GitHub repository access, we inject an opaque secret (`repo-sentinel`) containing an access token into the `argocd` namespace with username `x-access-token`. Argo CD's repo-server decrypts secrets and authenticates to Git in-memory, ensuring no credentials or plaintext secrets exist in repository history or CI logs.
