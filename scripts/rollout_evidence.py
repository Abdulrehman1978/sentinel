#!/usr/bin/env python3
"""Capture raw Kubernetes evidence for a live Phase 8 model rollout.

Start this watcher before opening the model-release PR. It records Rollout transitions,
AnalysisRun results, Kubernetes events, and Traefik's observed stable/canary weights under
``results/rollouts/``. It does not change cluster state.
"""

from __future__ import annotations

import argparse
import json
import platform
import subprocess
import time
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

NAMESPACE = "sentinel-serving"
ROLLOUT_NAME = "inference-api"
TRAEFIK_SERVICE = "inference-api-weighted"
STABLE_SERVICE = "inference-api-stable"
CANARY_SERVICE = "inference-api-canary"
Clock = Callable[[], float]
Sleep = Callable[[float], None]
Now = Callable[[], datetime]


def parse_timestamp(value: str) -> datetime:
    """Parse an ISO-8601 timestamp with a required timezone and normalize to UTC."""
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        raise ValueError("timestamp must include a timezone, for example 2026-12-10T10:00:00Z")
    return parsed.astimezone(UTC)


def kubectl_json(*args: str) -> dict[str, Any]:
    """Run a read-only kubectl get and parse an object response."""
    result = subprocess.run(
        ["kubectl", *args, "-o", "json"], check=True, capture_output=True, text=True
    )
    payload: Any = json.loads(result.stdout)
    if not isinstance(payload, dict):
        raise ValueError("kubectl returned JSON that was not an object")
    return payload


def configured_model_version(
    deployment: dict[str, Any], configmap_reader: Callable[[str], dict[str, Any]] | None = None
) -> str | None:
    """Read the deployment's pinned model version, resolving the generated ConfigMap key."""
    containers = (
        deployment.get("spec", {}).get("template", {}).get("spec", {}).get("containers", [])
    )
    for container in containers:
        for variable in container.get("env", []):
            if variable.get("name") != "SENTINEL_MODEL_VERSION":
                continue
            if "value" in variable:
                return str(variable["value"]) or "alias"
            key_ref = variable.get("valueFrom", {}).get("configMapKeyRef", {})
            name = key_ref.get("name")
            key = key_ref.get("key")
            if name and key and configmap_reader:
                configmap = configmap_reader(str(name))
                return str(configmap.get("data", {}).get(key, "")) or "alias"
            return None
    return "alias"


def traefik_weights(resource: dict[str, Any]) -> dict[str, int | None]:
    """Return stable/canary weights from the live TraefikService object."""
    weights: dict[str, int | None] = {STABLE_SERVICE: None, CANARY_SERVICE: None}
    services = resource.get("spec", {}).get("weighted", {}).get("services", [])
    for service in services:
        name = service.get("name")
        if name in weights:
            value = service.get("weight")
            weights[name] = int(value) if value is not None else None
    return weights


def analysis_summary(resource: dict[str, Any], started_at: datetime) -> list[dict[str, Any]]:
    """Summarize AnalysisRuns belonging to this release, preserving raw measurements."""
    items = resource.get("items", [])
    summaries: list[dict[str, Any]] = []
    for item in items:
        status = item.get("status", {})
        run_start = status.get("startedAt")
        if run_start and parse_timestamp(str(run_start)) < started_at:
            continue
        summaries.append(
            {
                "name": item.get("metadata", {}).get("name"),
                "phase": status.get("phase", "Pending"),
                "started_at": run_start,
                "completed_at": status.get("completedAt"),
                "message": status.get("message"),
                "metrics": status.get("metricResults", []),
            }
        )
    return summaries


def event_time(event: dict[str, Any]) -> str | None:
    """Pick the most precise timestamp available from a core/v1 or events.k8s.io event."""
    series = event.get("series", {})
    value = (
        event.get("eventTime")
        or series.get("lastObservedTime")
        or event.get("lastTimestamp")
        or event.get("firstTimestamp")
        or event.get("metadata", {}).get("creationTimestamp")
    )
    return str(value) if value is not None else None


def event_summary(resource: dict[str, Any]) -> list[dict[str, Any]]:
    """Keep event timestamps, reasons, involved objects, and messages for audit."""
    return [
        {
            "time": event_time(event),
            "reason": event.get("reason"),
            "type": event.get("type"),
            "object": event.get("involvedObject", {}),
            "message": event.get("message"),
            "count": event.get("count"),
        }
        for event in resource.get("items", [])
    ]


def snapshot() -> dict[str, Any]:
    """Read all live resources required to interpret a rollout result."""
    rollout = kubectl_json("get", "rollout", ROLLOUT_NAME, "-n", NAMESPACE)
    deployment_name = rollout.get("spec", {}).get("workloadRef", {}).get("name") or ROLLOUT_NAME
    deployment = kubectl_json("get", "deployment", deployment_name, "-n", NAMESPACE)

    def read_configmap(name: str) -> dict[str, Any]:
        return kubectl_json("get", "configmap", name, "-n", NAMESPACE)

    version = configured_model_version(deployment, read_configmap)
    return {
        "rollout": rollout,
        "deployment": deployment,
        "configured_model_version": version,
        "analysis_runs": kubectl_json("get", "analysisruns", "-n", NAMESPACE),
        "events": kubectl_json("get", "events", "-n", NAMESPACE),
        "traefik_service": kubectl_json("get", "traefikservice", TRAEFIK_SERVICE, "-n", NAMESPACE),
    }


def compact_state(
    data: dict[str, Any], started_at: datetime, observed_at: str | None = None
) -> dict[str, Any]:
    """Build a small timeline item from a full resource snapshot."""
    rollout = data["rollout"]
    metadata = rollout.get("metadata", {})
    status = rollout.get("status", {})
    return {
        "observed_at": observed_at or datetime.now(UTC).isoformat(),
        "generation": metadata.get("generation"),
        "observed_generation": status.get("observedGeneration"),
        "phase": status.get("phase", "Unknown"),
        "message": status.get("message"),
        "stable_hash": status.get("stableRS"),
        "current_hash": status.get("currentPodHash"),
        "configured_model_version": data.get("configured_model_version"),
        "weights": traefik_weights(data["traefik_service"]),
        "analysis_runs": analysis_summary(data["analysis_runs"], started_at),
    }


def generation_observed(state: dict[str, Any]) -> bool:
    """Whether the controller has processed the latest Rollout generation."""
    try:
        return int(state.get("observed_generation") or 0) >= int(state.get("generation") or 1)
    except (TypeError, ValueError):
        return False


def is_restored(state: dict[str, Any]) -> bool:
    """Whether traffic is fully routed to stable and no traffic goes to canary."""
    weights = state.get("weights", {})
    stable = weights.get(STABLE_SERVICE)
    canary = weights.get(CANARY_SERVICE)
    return bool(stable == 100 and canary == 0)


def failed_analysis_time(summaries: list[dict[str, Any]]) -> str | None:
    """Return the earliest failed/error AnalysisRun completion timestamp."""
    failed = [
        item.get("completed_at")
        for item in summaries
        if item.get("phase") in {"Failed", "Error"} and item.get("completed_at")
    ]
    return min((str(value) for value in failed), default=None)


def elapsed_seconds(start: str, end: str | None) -> float | None:
    """Return elapsed seconds between aware timestamps, or None when end is unavailable."""
    if not end:
        return None
    return round((parse_timestamp(end) - parse_timestamp(start)).total_seconds(), 3)


def observe(
    *,
    started_at: datetime,
    candidate_version: str,
    expected: str,
    interval: int,
    timeout: int,
    get_snapshot: Callable[[], dict[str, Any]] = snapshot,
    clock: Clock = time.monotonic,
    sleep: Sleep = time.sleep,
    now: Now = lambda: datetime.now(UTC),
) -> dict[str, Any]:
    """Watch until the requested candidate is Healthy or Degraded with stable traffic restored."""
    if expected not in {"promoted", "rolled-back"}:
        raise ValueError("expected must be 'promoted' or 'rolled-back'")
    target_phase = "Healthy" if expected == "promoted" else "Degraded"
    deadline = clock() + timeout
    timeline: list[dict[str, Any]] = []
    previous_key: tuple[Any, ...] | None = None
    final_snapshot: dict[str, Any] | None = None
    terminal_state: dict[str, Any] | None = None
    candidate_observed = False
    while clock() < deadline:
        data = get_snapshot()
        state = compact_state(data, started_at, now().astimezone(UTC).isoformat())
        final_snapshot = data
        stable_for_candidate = state.get("configured_model_version") == candidate_version
        if stable_for_candidate and state.get("current_hash") != state.get("stable_hash"):
            candidate_observed = True
        if stable_for_candidate or candidate_observed:
            key = (
                state.get("phase"),
                state.get("stable_hash"),
                state.get("current_hash"),
                json.dumps(state.get("weights", {}), sort_keys=True),
                tuple((run.get("name"), run.get("phase")) for run in state["analysis_runs"]),
            )
            if key != previous_key:
                timeline.append(state)
                previous_key = key
            if generation_observed(state) and state.get("phase") == target_phase:
                if expected == "promoted" and candidate_observed:
                    terminal_state = state
                    break
            if (
                expected == "rolled-back"
                and candidate_observed
                and generation_observed(state)
                and failed_analysis_time(state["analysis_runs"])
                and is_restored(state)
            ):
                # The revert PR may already have changed the desired version and moved the
                # Rollout past Degraded; a failed candidate analysis plus stable-only routing
                # still proves this candidate was rolled back.
                terminal_state = state
                break
        sleep(interval)

    observed_at = now().astimezone(UTC).isoformat()
    terminal_phase = terminal_state.get("phase") if terminal_state else "TimedOut"
    summaries = (
        analysis_summary(final_snapshot["analysis_runs"], started_at) if final_snapshot else []
    )
    failed_at = failed_analysis_time(summaries)
    restored_at = (
        terminal_state.get("observed_at")
        if terminal_state and is_restored(terminal_state)
        else None
    )
    return {
        "schema_version": 1,
        "mode": expected,
        "candidate_version": candidate_version,
        "started_at": started_at.isoformat(),
        "finished_observing_at": observed_at,
        "git_sha": _git_sha(),
        "host": {"platform": platform.platform(), "python": platform.python_version()},
        "observation_interval_seconds": interval,
        "terminal_phase": terminal_phase,
        "candidate_observed": candidate_observed,
        "verdict": "passed" if terminal_state else "incomplete",
        "elapsed_seconds_from_release_start": elapsed_seconds(
            started_at.isoformat(), terminal_state.get("observed_at") if terminal_state else None
        ),
        "first_failed_analysis_completed_at": failed_at,
        "stable_traffic_restored_observed_at": restored_at,
        "rollback_seconds_from_failed_analysis": elapsed_seconds(failed_at, restored_at)
        if failed_at and restored_at
        else None,
        "timing_note": (
            "The analysis completion time is from Kubernetes status. Traffic restoration time is "
            "the first client observation of Traefik weights stable=100/canary=0, so rollback "
            "duration is bounded by the polling interval. Raw events and status are retained."
        ),
        "timeline": timeline,
        "rollout_conditions": (
            final_snapshot.get("rollout", {}).get("status", {}).get("conditions", [])
            if final_snapshot
            else []
        ),
        "kubernetes_events": (event_summary(final_snapshot["events"]) if final_snapshot else []),
        "analysis_runs": summaries,
        "final_traffic_weights": (
            traefik_weights(final_snapshot["traefik_service"]) if final_snapshot else {}
        ),
        "raw_final_snapshot": final_snapshot,
    }


def _git_sha() -> str:
    """Read the current short Git SHA without failing evidence capture outside a checkout."""
    try:
        result = subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"], check=True, capture_output=True, text=True
        )
        return result.stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return "unknown"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--started-at", required=True, help="release PR/merge start time, ISO 8601 with timezone"
    )
    parser.add_argument(
        "--candidate-version", required=True, help="numeric MLflow version pinned for this run"
    )
    parser.add_argument("--expect", required=True, choices=("promoted", "rolled-back"))
    parser.add_argument("--output", required=True, type=Path, help="raw JSON output path")
    parser.add_argument("--interval", type=int, default=5, help="observation interval in seconds")
    parser.add_argument(
        "--timeout", type=int, default=3600, help="maximum observation period in seconds"
    )
    args = parser.parse_args()
    if args.interval < 1 or args.timeout < args.interval:
        parser.error("--interval must be positive and --timeout must be at least --interval")
    if (
        not args.candidate_version.isascii()
        or not args.candidate_version.isdecimal()
        or int(args.candidate_version) < 1
    ):
        parser.error("--candidate-version must be a positive ASCII integer")

    try:
        evidence = observe(
            started_at=parse_timestamp(args.started_at),
            candidate_version=str(int(args.candidate_version)),
            expected=args.expect,
            interval=args.interval,
            timeout=args.timeout,
        )
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(evidence, indent=2) + "\n", encoding="utf-8")
    except (OSError, subprocess.CalledProcessError, json.JSONDecodeError, ValueError) as exc:
        parser.exit(1, f"Could not capture rollout evidence: {exc}\n")

    print(f"Wrote {evidence['verdict']} Phase 8 evidence to {args.output}")
    return 0 if evidence["verdict"] == "passed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
