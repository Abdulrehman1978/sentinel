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
| `bsdutils` / `util-linux` / `libblkid1` / `libmount1` / `libsmartcols1` / `libuuid1` / `login` / `mount` | `CVE-2026-76642`, `CVE-2026-78408`, `CVE-2026-78409`, `CVE-2026-78410` | HIGH | `affected` (no upstream fix) | Container runs as unprivileged UID `10001:10001` (`sentinel`). Namespace manipulation tools (`nsenter`, `mount`) require `CAP_SYS_ADMIN`, which is not granted to the container. |
| `curl` / `libcurl4t64` | `CVE-2026-12064`, `CVE-2026-8458` | HIGH | `affected` (no upstream fix) | `curl` is used solely by Docker's internal HTTP healthcheck (`localhost:8000/healthz`). It never connects to untrusted remote endpoints or SSH hosts. |
| `libgssapi-krb5-2` / `libk5crypto3` / `libkrb5-3` / `libkrb5support0` | `CVE-2026-107364`, `CVE-2026-112315`–`CVE-2026-112323`, `CVE-2026-118380` | HIGH | `affected` (no upstream fix) | Kerberos/KDC daemons are not running in the container. The library is a passive indirect dependency of curl. |
| `libsystemd0` / `libudev1` | `CVE-2026-16742` | HIGH | `affected` (no upstream fix) | Systemd / systemd-homed does not run inside the container; init system is absent (entrypoint is direct Python process). |
| `libtinfo6` / `ncurses-base` | `CVE-2025-69720` | HIGH | `affected` (no upstream fix) | Terminal buffer overflow vulnerability. No interactive TTY is attached to the inference service in production. |
| `perl-base` | `CVE-2026-9538` | HIGH | `fix_deferred` (Debian security tracker) | Archive::Tar vulnerability. No Perl execution is exposed to external requests or input streams. |

### Compensating Controls Summary
1. **Least Privilege Execution:** The process runs strictly as unprivileged user `sentinel` (UID 10001, GID 10001).
2. **Capability Dropping:** In Kubernetes, all capabilities (`ALL`) will be dropped in securityContext; `allowPrivilegeEscalation: false` and `readOnlyRootFilesystem: true` (with tmpfs on /tmp) will be enforced.
3. **No Ingress to OS Binaries:** The only entrypoint is the FastAPI ASGI process on port 8000. All incoming payloads are strictly validated through Pydantic models before processing.
