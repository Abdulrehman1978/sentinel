# Security Vulnerability Exceptions & Upstream Deferred CVEs

> **Review Date:** 2026-11-21
> **Expiry / Next Review Date:** 2027-02-19 (90 days)
> **Tool & Scanner Version:** Trivy `v0.76.2` (`aquasec/trivy:0.76.2`)
> **Target Image:** `sentinel-inference-api:v1.0.0`
> **Status:** Fully Audited — 0 Unremediated Application Vulnerabilities.

---

## 1. Application Layer (Python Virtualenv)

**Finding:** **0 HIGH, 0 CRITICAL vulnerabilities**.

- All runtime application dependencies are pinned in `uv.lock`.
- Non-runtime build and packaging utilities (`wheel`, `pip`, `setuptools`) and base image system site-packages (`/usr/local/lib/python3.11/site-packages/*`) are completely purged from the final runtime container image in the multi-stage Docker build.
- This eliminated upstream wheel privilege escalation (`CVE-2026-24049`) and jaraco.context path traversal (`CVE-2026-23949`).

---

## 2. Operating System Layer (Debian 13 Trixie Base Image)

The following vulnerabilities originate from the official upstream base image `python:3.11-slim` (Debian GNU/Linux 13 / Trixie). All available Debian security updates were installed during build via `apt-get upgrade -y`.

The remaining findings below currently have **no fixed upstream package** released in the Debian security repository (`Status: affected` or `Status: fix_deferred`):

| Package | CVE | Upstream Severity | Upstream Status | Compensating Controls & Risk Assessment |
|---|---|---|---|---|
| `bsdutils` / `util-linux` / `libblkid1` / `libmount1` / `libsmartcols1` / `libuuid1` / `login` / `mount` | `CVE-2026-76642`, `CVE-2026-78408`, `CVE-2026-78409`, `CVE-2026-78410` | HIGH | `affected` (no upstream fix) | Container runs as unprivileged UID `10001:10001` (`sentinel`). Namespace manipulation tools (`nsenter`, `mount`) require `CAP_SYS_ADMIN`, which is dropped (`cap_drop: ALL`). |
| `libacl1` | `CVE-2026-54369` | HIGH | `affected` (no upstream fix) | Symlink traversal privilege escalation in `setfacl`/`getfacl`. The container runs as unprivileged UID 10001 with read-only rootfs; no user file system mutations permitted. |
| `curl` / `libcurl4t64` | `CVE-2026-12064`, `CVE-2026-8458` | HIGH | `affected` (no upstream fix) | Removed from runtime image; healthchecks execute via Python's built-in `urllib.request`. |
| `libgssapi-krb5-2` / `libk5crypto3` / `libkrb5-3` / `libkrb5support0` | `CVE-2026-107364`, `CVE-2026-112315`–`CVE-2026-112323`, `CVE-2026-118380`, `CVE-2026-119079`, `CVE-2026-71199`, `CVE-2026-71200` | HIGH | `affected` (no upstream fix) | Kerberos/KDC daemons do not run in the container. No Kerberos auth tickets or KDC communication is performed. |
| `libsqlite3-0` | `CVE-2026-119373`, `CVE-2026-119374`, `CVE-2026-119379` | HIGH | `affected` (no upstream fix) | SQLite FTS5 extension issues. Sentinel inference API utilizes PostgreSQL for persistence; no untrusted SQLite databases or FTS5 indices are accessed. |
| `libssl3t64` / `openssl` / `openssl-provider-legacy` | `CVE-2026-107494`, `CVE-2026-124709` | HIGH | `affected` (no upstream fix) | Denial of Service via unbounded QUIC frame queueing or memory leaks in OpenSSL QUIC stream handling. Uvicorn/FastAPI operates strictly over HTTP/1.1; QUIC/HTTP3 transport is not enabled or exposed. |
| `libsystemd0` / `libudev1` | `CVE-2026-16742` | HIGH | `affected` (no upstream fix) | Systemd / systemd-homed does not run inside the container; init system is absent (entrypoint is direct Python process). |
| `libtinfo6` / `ncurses-base` | `CVE-2025-69720` | HIGH | `affected` (no upstream fix) | Terminal buffer overflow vulnerability. No interactive TTY is attached to the inference service in production. |
| `perl-base` | `CVE-2026-9538` | HIGH | `fix_deferred` (Debian security tracker) | Archive::Tar vulnerability. No Perl execution is exposed to external requests or input streams. |

### Compensating Controls Summary
1. **Least Privilege Execution:** The process runs strictly as unprivileged user `sentinel` (UID 10001, GID 10001).
2. **Capability Dropping:** In Kubernetes, all capabilities (`ALL`) will be dropped in securityContext; `allowPrivilegeEscalation: false` and `readOnlyRootFilesystem: true` (with tmpfs on /tmp) are enforced.
3. **No Ingress to OS Binaries:** The only entrypoint is the FastAPI ASGI process on port 8000. All incoming payloads are strictly validated through Pydantic models before processing.

---

## 3. Upstream Infrastructure Layer: Apache Airflow (`apache/airflow:2.10.5-python3.11`)

> **Review Date:** 2026-11-23  
> **Expiry / Next Review Date:** 2027-02-21 (90 days)  
> **Tool & Scanner Version:** Trivy `v0.76.2` (`aquasec/trivy:0.76.2`)  
> **Target Image:** `apache/airflow:2.10.5-python3.11` (Official upstream multi-architecture image)  
> **Upstream Maintenance Status:** Airflow 2.10.5 is the latest release in the 2.10.x LTS line (confirmed 2026-11-23, no 2.10.6 exists).  
> **Status:** Audited with Compensating Controls & Defense-in-Depth Isolation.

### Upstream Vulnerability Breakdown
The official vendor image packages a complete Debian 12 (Bookworm) OS, build tools, database drivers, and a standalone Docker CLI binary:
- **Debian 12.9 OS Layer**: 409 vulnerabilities (386 HIGH, 23 CRITICAL)
- **Bundled Python Packages Layer**: 118 vulnerabilities (106 HIGH, 12 CRITICAL)
- **Packaged Docker CLI Go Binary**: 26 vulnerabilities (25 HIGH, 1 CRITICAL)
- **Grand Total**: 553 vulnerabilities (517 HIGH, 36 CRITICAL)

### Compensating Controls & Defense-in-Depth Isolation
1. **Calico NetworkPolicy Egress/Ingress Isolation**:
   Airflow is restricted via `mlops-network-policy.yaml` to communicate solely with its dedicated database (`sentinel_airflow` on port 5432), MinIO (port 9000), MLflow (port 5000), and the Kubernetes API server (port 443/6443). Airflow has **zero egress** to the public internet and **zero network connectivity** to serving pods (`sentinel-serving`).
2. **KubernetesPodOperator (KPO) Workload Isolation**:
   No user code, model training, or feature transformation runs inside Airflow's Python runtime. All pipeline workloads are dispatched as ephemeral `sentinel-training` pods executing under restricted Pod Security Standards (`non-root`, `readOnlyRootFilesystem: true`, `drop: [ALL]`).
3. **No External Ingress**:
   Airflow webserver and scheduler are internal cluster services with no NodePort or LoadBalancer. Access is strictly gated via administrative `kubectl port-forward` to loopback `127.0.0.1:8081` requiring rotated credentials loaded via SOPS Secret.
4. **Lifecycle & Review Policy**:
   The upstream image will be reviewed quarterly or upon any official upstream patch release in the 2.10.x line.
