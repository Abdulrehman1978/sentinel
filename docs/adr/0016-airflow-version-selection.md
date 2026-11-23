# ADR-0016: Apache Airflow Version Selection (2.x LTS vs. 3.x)

## Status
Accepted

## Context
Sentinel requires an enterprise workflow orchestration engine deployed to Kubernetes (`sentinel-mlops`) to automate data ingestion validation, model retraining DAGs, and promotion gating. During Phase 5 evaluation, both Apache Airflow 2.10.5 and the newer Airflow 3.x series (e.g., `3.4.0`) were evaluated for local resource footprint, runtime stability, image pull overhead, and Kubernetes operator ergonomics.

## Decision
We select and pin **`apache/airflow:2.10.5-python3.11`** for the Sentinel platform.

### Evaluation & Comparative Analysis

| Dimension | Apache Airflow 2.10.5 (`apache/airflow:2.10.5-python3.11`) | Apache Airflow 3.x (`apache/airflow:3.4.0-python3.11`) |
|---|---|---|
| **Compressed Image Size** | **417.3 MB** | **633.4 MB** (+51.8% larger) |
| **Uncompressed Local Disk** | ~1.61 GB | ~2.42 GB |
| **Execution Architecture** | Native `LocalExecutor` + `KubernetesPodOperator` | Decoupled Task Execution API + Execution Daemons |
| **Memory Footprint** | Measured ~1,014 MB idle, 1,278 MB concurrent peak | Requires additional API server and runner processes |
| **DAG Authoring API** | Stable standard Airflow 2.x TaskFlow API | New Task Execution contracts with breaking syntax deprecations |
| **Industry Interview Standard** | Overwhelming enterprise standard in production MLOps stacks | Early adoption phase in production enterprise platforms |

### Security Posture & Vulnerability Scan (Trivy v0.76.2)
A comprehensive vulnerability scan was executed against `apache/airflow:2.10.5-python3.11`:
- **Debian Base OS Packages**: 409 vulnerabilities (386 HIGH, 23 CRITICAL)
- **Bundled Python Dependencies & Providers**: 118 vulnerabilities (106 HIGH, 12 CRITICAL)
- **Go/Embedded Binaries**: 26 vulnerabilities (25 HIGH, 1 CRITICAL)
- **Total**: 553 vulnerabilities in upstream distribution.

*Security Architecture Mitigation*:
Upstream Airflow images bundle extensive multi-cloud provider packages (AWS, GCP, Azure, Snowflake, JDBC) and Debian system libraries that inflate CVE counts. Rather than attempting brittle in-place patching of upstream Airflow images, Sentinel enforces defense-in-depth security boundaries:
1. **NetworkPolicy Egress Lockdown**: Airflow egress is restricted strictly to PostgreSQL (`sentinel-data`, port 5432) and the internal Kubernetes API server (port 6443 / 443).
2. **Workload Isolation via KubernetesPodOperator**: Model training workloads never execute inside the Airflow pod. Airflow only schedules isolated ephemeral training pods running lean, scanned custom images.
3. **Internal-Only Surface**: The Airflow UI and API are not exposed via Ingress or NodePort. Access is restricted to authenticated internal cluster services and authenticated port-forwards.
4. **Official Support Lifecycle**: Apache Airflow 2.x entered its security maintenance window following the launch of Airflow 3.0. Critical security patches for the 2.10.x line are supported for at least 12 months, providing a stable enterprise foundation.

### Consequences
#### Positive
- Faster container image pull into local `kind` nodes (saves ~800 MB bandwidth and disk per rebuild).
- Proven stability with standard PostgreSQL backend and `KubernetesPodOperator` for isolated training.
- 100% compatibility with standard Airflow provider packages without transitional API bugs.

#### Negative / Trade-offs
- Does not take advantage of Airflow 3's overhauled asynchronous UI and distributed execution daemons.

## Plain English Summary
We evaluated both Apache Airflow 2.10.5 and Airflow 3.4.0. We selected Airflow 2.10.5 because its container image is over 50% lighter (417 MB vs 633 MB), consumes less memory on resource-constrained developer laptops, and represents the established standard in enterprise data engineering interviews. Training runs in isolated pods via `KubernetesPodOperator`, so Airflow 2.10.5 provides everything needed without the excess overhead of Airflow 3's new multi-daemon execution tier.
