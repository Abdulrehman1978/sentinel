# ADR 0012: HostPath Volume Ownership and Pod Security Standards for Data Services

## Context
In Sentinel's local Kubernetes architecture (Kind), data persistence across cluster destruction and recreation relies on `hostPath` mounts (`extraMounts` from `~/.sentinel/kind-data/...`).

Under Kubernetes Pod Security Standards, the **restricted** profile requires:
- `runAsNonRoot: true`
- `allowPrivilegeEscalation: false`
- `capabilities.drop: ["ALL"]`
- `seccompProfile: {type: RuntimeDefault}`

Two critical challenges arise when running data services (PostgreSQL and MinIO) under these constraints:
1. **`fsGroup` Inapplicability to `hostPath`**:
   In Kubernetes, `spec.securityContext.fsGroup` only applies to volume plugins that natively support ownership management (e.g. AWS EBS, GCE PersistentDisk, AzureDisk). According to official Kubernetes documentation and runtime behavior, **`hostPath` volumes ignore `fsGroup`**. Files mounted from the host retain their existing host UID, GID, and POSIX permissions.
2. **Insecure Workaround Rejection (`chmod 0777`)**:
   Setting `chmod 0777` on host directories allows any arbitrary local process to read and overwrite database files, violating fundamental security principles.
3. **Container Entrypoint Privilege Dropping**:
   The standard Docker Hub `postgres:16-alpine` image typically starts as `root` (`UID 0`) so its entrypoint script (`docker-entrypoint.sh`) can execute `chown -R postgres "$PGDATA"` before dropping privileges via `gosu` to `postgres` (`UID 70`). If a pod enforces `runAsNonRoot: true`, this entrypoint fails unless the data directory is already owned by `postgres`.

## Decision
We adopt the following architecture for volume ownership and Pod Security Admission:
1. **Host-Level Pre-Provisioning with Exact UIDs**:
   The cluster bootstrap script (`scripts/bootstrap_kind.sh`) pre-creates host mount directories and chowns them directly to the target non-root container UIDs with strict POSIX permissions:
   - PostgreSQL (`postgres:16-alpine`): `UID:GID 70:70`, mode `0700` (owner read/write/execute only).
   - MinIO (`cgr.dev/chainguard/minio`): `UID:GID 65532:65532`, mode `0750` (owner full, group read/execute).
2. **Rootless PostgreSQL Execution**:
   In `sentinel-data`, the PostgreSQL pod specification explicitly sets:
   ```yaml
   securityContext:
     runAsNonRoot: true
     runAsUser: 70
     runAsGroup: 70
     seccompProfile:
       type: RuntimeDefault
   ```
   Because the data directory is already owned by UID 70, `postgres` initializes the database directly via `initdb` without attempting `chown` or requiring root/`CAP_CHOWN`.
3. **Promotion to Restricted Pod Security Standard**:
   With non-root execution verified for both PostgreSQL (UID 70) and Chainguard MinIO (UID 65532), `sentinel-data` is configured with `pod-security.kubernetes.io/enforce: restricted`.

## Plain-English Explanation
Kubernetes `fsGroup` does not work on local folder mounts (`hostPath`). Rather than making the host folders world-writable (`0777`), we configure the bootstrap script to assign ownership directly to the database's user ID (`UID 70` for PostgreSQL Alpine) with private permissions (`0700`). Because the database container starts up and finds its folder already owned by itself, it skips its default root-only permission checks and runs entirely as a non-root user. This allows us to lock down the data namespace under Kubernetes' highest security bar (`restricted`).

## Consequences
### Positive
- Strict least-privilege: No containers run as root, and no capabilities (`CAP_CHOWN`, `CAP_SETUID`) are granted.
- Host security: Data files on the host are protected by strict `0700` and `0750` permissions.
- Full namespace hardening: Both `sentinel-serving` and `sentinel-data` enforce `restricted` Pod Security Standards.

### Negative / Trade-offs
- Bootstrap dependency: The host directories must be pre-created by `scripts/bootstrap_kind.sh` before pods schedule.
- Image coupling: Changing base images (e.g. from Alpine UID 70 to Debian UID 999) requires updating the UID in both the bootstrap script and the pod security context.
