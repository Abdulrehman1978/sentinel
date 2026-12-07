"""Static checks for the Phase 8 progressive-delivery component (ADR-0026).

These protect the properties the canary relies on without needing a cluster: step order,
analysis wiring, the hash labels the queries filter on, Traefik v3 API group, and the
per-pod Prometheus discovery that makes per-ReplicaSet metrics possible.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[2]
COMPONENT = ROOT / "infra" / "k8s" / "components" / "progressive-delivery"
PROMETHEUS = ROOT / "infra" / "k8s" / "base" / "monitoring" / "prometheus.yml"


def _docs(name: str) -> list[dict[str, Any]]:
    with (COMPONENT / name).open(encoding="utf-8") as fh:
        return [d for d in yaml.safe_load_all(fh) if d]


def _one(name: str, kind: str) -> dict[str, Any]:
    matches = [d for d in _docs(name) if d["kind"] == kind]
    assert len(matches) == 1, f"expected one {kind} in {name}"
    return matches[0]


@pytest.fixture(scope="module")
def rollout() -> dict[str, Any]:
    return _one("rollout.yaml", "Rollout")


@pytest.fixture(scope="module")
def template() -> dict[str, Any]:
    return _one("analysis-templates.yaml", "AnalysisTemplate")


def test_component_lists_every_manifest() -> None:
    kust = yaml.safe_load((COMPONENT / "kustomization.yaml").read_text(encoding="utf-8"))
    assert kust["kind"] == "Component"
    on_disk = {p.name for p in COMPONENT.glob("*.yaml")} - {"kustomization.yaml"}
    assert set(kust["resources"]) == on_disk


def test_rollout_reuses_the_deployment_template(rollout: dict[str, Any]) -> None:
    ref = rollout["spec"]["workloadRef"]
    assert ref == {
        "apiVersion": "apps/v1",
        "kind": "Deployment",
        "name": "inference-api",
        "scaleDown": "progressively",
    }
    assert "template" not in rollout["spec"]  # single source of the pod template


def test_canary_steps_are_5_25_50_100_with_analysis_before_each_increase(
    rollout: dict[str, Any],
) -> None:
    steps = rollout["spec"]["strategy"]["canary"]["steps"]
    weights = [s["setWeight"] for s in steps if "setWeight" in s]
    assert weights == [5, 25, 50, 100]
    # After each partial weight there is a pause, then analysis, before the next weight.
    for i, step in enumerate(steps):
        if "setWeight" in step and step["setWeight"] < 100:
            assert "pause" in steps[i + 1]
            assert "analysis" in steps[i + 2]
            assert "setWeight" in steps[i + 3]


def test_analysis_steps_pass_canary_and_stable_hashes(rollout: dict[str, Any]) -> None:
    analyses = [
        s["analysis"] for s in rollout["spec"]["strategy"]["canary"]["steps"] if "analysis" in s
    ]
    assert len(analyses) == 3
    for analysis in analyses:
        assert analysis["templates"] == [{"templateName": "inference-canary-health"}]
        args = {a["name"]: a["valueFrom"]["podTemplateHashValue"] for a in analysis["args"]}
        assert args == {"canary-hash": "Latest", "stable-hash": "Stable"}


def test_traffic_routing_uses_traefik_weighted_service(rollout: dict[str, Any]) -> None:
    canary = rollout["spec"]["strategy"]["canary"]
    assert canary["stableService"] == "inference-api-stable"
    assert canary["canaryService"] == "inference-api-canary"
    assert (
        canary["trafficRouting"]["traefik"]["weightedTraefikServiceName"]
        == "inference-api-weighted"
    )

    tsvc = _one("traefik-routing.yaml", "TraefikService")
    assert tsvc["apiVersion"] == "traefik.io/v1alpha1"  # Traefik v3 API group
    services = tsvc["spec"]["weighted"]["services"]
    assert {s["name"] for s in services} == {"inference-api-stable", "inference-api-canary"}
    assert all("weight" not in s for s in services)  # owned by Argo Rollouts, not Git


def test_every_metric_targets_the_canary_and_guards_against_no_data(
    template: dict[str, Any],
) -> None:
    metrics = template["spec"]["metrics"]
    names = {m["name"] for m in metrics}
    assert {
        "min-canary-traffic",
        "canary-error-rate",
        "canary-p95-latency",
        "score-mean-shift",
        "high-score-share-shift",
        "canary-model-loaded",
    } <= names
    for metric in metrics:
        query = metric["provider"]["prometheus"]["query"]
        assert 'rollouts_pod_template_hash="{{args.canary-hash}}"' in query, metric["name"]
        assert 'job="inference-api"' in query
        if metric["name"] != "min-canary-traffic":
            # No data must be inconclusive (pause), never a pass.
            assert "len(result) > 0" in metric["successCondition"]
            assert "len(result) > 0" in metric["failureCondition"]


def test_score_sanity_compares_canary_with_stable(template: dict[str, Any]) -> None:
    for name in ("score-mean-shift", "high-score-share-shift"):
        metric = next(m for m in template["spec"]["metrics"] if m["name"] == name)
        assert '"{{args.stable-hash}}"' in metric["provider"]["prometheus"]["query"]


def test_latency_threshold_matches_slo(template: dict[str, Any]) -> None:
    metric = next(m for m in template["spec"]["metrics"] if m["name"] == "canary-p95-latency")
    assert "result[0] < 0.1" in metric["successCondition"]
    assert "histogram_quantile(0.95" in metric["provider"]["prometheus"]["query"]


def test_prometheus_scrapes_inference_api_per_pod_with_rollout_hash() -> None:
    config = yaml.safe_load(PROMETHEUS.read_text(encoding="utf-8"))
    job = next(j for j in config["scrape_configs"] if j["job_name"] == "inference-api")
    assert "static_configs" not in job
    assert job["kubernetes_sd_configs"][0]["role"] == "pod"
    targets = {r.get("target_label") for r in job["relabel_configs"]}
    assert {"pod", "rollouts_pod_template_hash"} <= targets
