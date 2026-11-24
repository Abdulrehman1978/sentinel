# ADR-0020: Observability Stack Scope for Phase 6

**Date:** 2026-11-24
**Status:** Accepted
**Deciders:** Project maintainer

---

## Context

AGENTS.md §11.1 lists the full observability stack as: Prometheus, Alertmanager, Grafana,
Loki, OpenTelemetry Collector, and optionally Tempo/Jaeger. The local `kind` cluster runs
on a developer workstation with ~16 GB RAM. ADR-0004 gates idle cluster memory at < 4.5 GiB
(measured as `memory.stat anon`, not `memory.current`).

After Phase 5 closeout, the measured cluster `memory.stat anon` is **~2.88 GiB**.
Adding the Phase 6 monitoring stack (Prometheus + Alertmanager + Grafana + KSM +
StatsD exporter) is projected to consume an additional ~0.8–1.2 GiB, leaving
~0.3–0.7 GiB headroom against the ADR-0004 gate.

Adding Loki, Alloy (log collector), and Tempo (trace storage) would each add
~0.4–0.6 GiB, pushing total anon memory to ~4.8–5.5 GiB and **violating ADR-0004**.

## Decision

**Phase 6 scope: Prometheus + Alertmanager + Grafana + kube-state-metrics +
StatsD exporter + SLO recording rules + multi-window burn-rate alerts + runbooks.**

**Deferred from Phase 6:**
- **Loki** (log aggregation backend) — deferred; revisit if measured cluster memory allows after Phase 6 is stable
- **Alloy / Promtail** (log collector) — deferred with Loki
- **Tempo** (distributed trace storage) — deferred; revisit with Loki

**W3C trace context propagation is implemented** (W3C `traceparent` header parsing and
structured JSON log enrichment) **without a trace storage backend**. This provides
correlation IDs in logs and passes trace context downstream, enabling future Tempo
integration with zero code changes.

## Rationale

| Option | RAM cost | ADR-0004 compliant | Phase 6 delivered |
|---|---|---|---|
| Full stack (Loki + Alloy + Tempo) | +1.8–2.4 GiB | ❌ violates gate | Yes |
| Core stack only (this ADR) | +0.8–1.2 GiB | ✅ passes gate | Partial |
| Core + Loki only | +1.3–1.6 GiB | ⚠️ borderline | Yes |

Choosing the core stack keeps the cluster within the memory gate and avoids the risk
of Airflow/MLflow OOMs during Phase 7 retraining. W3C trace propagation is cheap
(no additional pods) and preserves observability value with no backend overhead.

## Consequences

**Positive:**
- ADR-0004 gate remains green after Phase 6 deploy
- SLO alerting and dashboards are fully functional
- Trace correlation IDs available in structured logs immediately

**Negative:**
- Log query (Grafana → Loki Explore) is unavailable until a later phase
- Distributed traces cannot be visualised without Tempo; trace IDs in logs only
- Airflow metric panels depend on StatsD exporter; if cut, panels disappear (no built-in fallback in Airflow 2.10)

## Deviation from AGENTS.md §11.1

AGENTS.md §11.1 lists "Loki + Promtail (or Alloy)" and "OpenTelemetry Collector + Tempo/Jaeger optional".
Phase 6 omits Loki, Alloy, and Tempo. The Phase 6 acceptance criteria in AGENTS.md are updated to reflect
this scope. KNOWN_LIMITATIONS.md records the deferral. This deviation is not a permanent drop — the
components will be revisited at the start of Phase 7 after measured memory headroom is confirmed.

## Related

- [ADR-0004](0004-orchestrator-selection.md) — memory governance gate (anon < 4.5 GiB)
- [ADR-0021](0021-slo-definitions-and-burn-rates.md) — SLO definitions and monitoring stack correctness
- [docs/SLOs.md](../SLOs.md) — canonical SLO arithmetic
- [docs/KNOWN_LIMITATIONS.md](../KNOWN_LIMITATIONS.md) — deferred components
