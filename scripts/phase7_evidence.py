#!/usr/bin/env python3
"""scripts/phase7_evidence.py

Phase 7 acceptance evidence harness (AGENTS.md section 12, Phase 7):

* ``e2e``  - inject drift with the traffic simulator, then measure:
             time-to-detect   (injection -> drift monitor ``alert_active``),
             time-to-trigger  (injection -> orchestrator records an *accepted* retrain),
             time-to-retrain  (injection -> the retraining DAG run reaches a terminal state),
             and check that a replayed duplicate alert is *rejected* (no duplicate retrain).
* ``soak`` - leave traffic stable (no injection) for N minutes and count drift-alert
             transitions and accepted retrains (flapping check).

Every run writes one raw JSON file under ``results/phase7/``. Numbers in docs and the
resume must come from these files (AGENTS.md rule 5). The script talks only to HTTP APIs,
so run it with port-forwards to the kind cluster, e.g.:

    kubectl -n sentinel-serving    port-forward svc/traffic-simulator    8090:8090 &
    kubectl -n sentinel-monitoring port-forward svc/drift-monitor        8086:8086 &
    kubectl -n sentinel-mlops      port-forward svc/retrain-orchestrator 8085:8085 &
    kubectl -n sentinel-mlops      port-forward svc/airflow              8080:8080 &
    SENTINEL_SIM_TOKEN=... SENTINEL_ORCH_TOKEN=... AIRFLOW_USERNAME=... AIRFLOW_PASSWORD=... \\
        uv run python scripts/phase7_evidence.py e2e --drift-type covariate_shift

Tokens and passwords are read from environment variables only, never from arguments.
"""

from __future__ import annotations

import argparse
import json
import os
import platform
import subprocess
import sys
import time
from collections.abc import Callable
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import httpx

TERMINAL_DAG_STATES = {"success", "failed"}
RETRAIN_DAG_ID = "train_evaluate_register"

Clock = Callable[[], float]
Sleep = Callable[[float], None]


# --------------------------------------------------------------------------------------
# Pure helpers (unit-tested in tests/unit/test_phase7_evidence.py)
# --------------------------------------------------------------------------------------


def parse_ts(value: str) -> datetime:
    """Parse an ISO-8601 timestamp (``Z`` or offset) into an aware UTC datetime."""
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=UTC)
    return parsed.astimezone(UTC)


def seconds_between(start: str | None, end: str | None) -> float | None:
    """Seconds from ``start`` to ``end``; None when either is missing."""
    if not start or not end:
        return None
    return round((parse_ts(end) - parse_ts(start)).total_seconds(), 3)


def first_accepted_retrain_after(rows: list[dict[str, Any]], after: str) -> dict[str, Any] | None:
    """Earliest orchestrator audit row with decision ``accepted`` created at/after ``after``."""
    cutoff = parse_ts(after)
    accepted = [
        r
        for r in rows
        if r.get("decision") == "accepted"
        and r.get("created_at")
        and parse_ts(str(r["created_at"])) >= cutoff
    ]
    if not accepted:
        return None
    return min(accepted, key=lambda r: parse_ts(str(r["created_at"])))


def first_dag_run_after(runs: list[dict[str, Any]], after: str) -> dict[str, Any] | None:
    """Earliest Airflow DAG run whose ``start_date`` (or ``logical_date``) is at/after ``after``."""
    cutoff = parse_ts(after)
    candidates = []
    for run in runs:
        started = run.get("start_date") or run.get("logical_date") or run.get("execution_date")
        if started and parse_ts(str(started)) >= cutoff:
            candidates.append((parse_ts(str(started)), run))
    if not candidates:
        return None
    return min(candidates, key=lambda pair: pair[0])[1]


def count_transitions(samples: list[bool]) -> int:
    """Number of state changes in a sequence of alert_active samples (flapping metric)."""
    return sum(1 for prev, cur in zip(samples, samples[1:], strict=False) if prev != cur)


def wait_until(
    probe: Callable[[], Any],
    timeout_s: float,
    interval_s: float,
    clock: Clock = time.monotonic,
    sleep: Sleep = time.sleep,
) -> Any:
    """Call ``probe`` until it returns a truthy value or ``timeout_s`` passes.

    Returns the truthy value, or None on timeout. Probe exceptions (e.g. a port-forward
    blip) count as "not yet" so one network error does not abort a 40-minute run.
    """
    deadline = clock() + timeout_s
    while True:
        try:
            result = probe()
        except httpx.HTTPError:
            result = None
        if result:
            return result
        if clock() >= deadline:
            return None
        sleep(interval_s)


def utc_now() -> str:
    return datetime.now(UTC).isoformat()


# --------------------------------------------------------------------------------------
# Evidence record
# --------------------------------------------------------------------------------------


@dataclass
class Evidence:
    mode: str
    started_at: str
    git_sha: str
    host: dict[str, Any]
    params: dict[str, Any]
    timestamps: dict[str, str | None] = field(default_factory=dict)
    durations_s: dict[str, float | None] = field(default_factory=dict)
    checks: dict[str, Any] = field(default_factory=dict)
    raw: dict[str, Any] = field(default_factory=dict)
    verdict: str = "incomplete"
    notes: list[str] = field(default_factory=list)


def git_sha() -> str:
    try:
        out = subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"], capture_output=True, text=True, check=True
        )
        return out.stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return "unknown"


def host_info() -> dict[str, Any]:
    return {
        "platform": platform.platform(),
        "python": platform.python_version(),
        "cpu_count": os.cpu_count(),
    }


def write_evidence(evidence: Evidence, out_dir: Path) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    path = out_dir / f"{evidence.mode}_{stamp}.json"
    path.write_text(json.dumps(asdict(evidence), indent=2, default=str) + "\n", encoding="utf-8")
    return path


# --------------------------------------------------------------------------------------
# HTTP clients
# --------------------------------------------------------------------------------------


@dataclass
class Endpoints:
    sim: str
    drift: str
    orch: str
    airflow: str
    sim_token: str
    orch_token: str
    airflow_user: str
    airflow_password: str


class Sentinel:
    """Thin synchronous wrappers over the Phase 7 service APIs."""

    def __init__(self, ep: Endpoints, client: httpx.Client) -> None:
        self.ep = ep
        self.client = client

    def _bearer(self, token: str) -> dict[str, str]:
        return {"Authorization": f"Bearer {token}"} if token else {}

    def _airflow_auth(self) -> httpx.BasicAuth | None:
        if self.ep.airflow_user and self.ep.airflow_password:
            return httpx.BasicAuth(self.ep.airflow_user, self.ep.airflow_password)
        return None

    def drift_status(self) -> dict[str, Any]:
        resp = self.client.get(f"{self.ep.drift}/v1/status")
        resp.raise_for_status()
        data: dict[str, Any] = resp.json()
        return data

    def sim_status(self) -> dict[str, Any]:
        resp = self.client.get(f"{self.ep.sim}/v1/status")
        resp.raise_for_status()
        data: dict[str, Any] = resp.json()
        return data

    def inject(self, drift_type: str, amount_multiplier: float) -> dict[str, Any]:
        resp = self.client.post(
            f"{self.ep.sim}/v1/drift/inject",
            json={"drift_type": drift_type, "amount_multiplier": amount_multiplier},
            headers=self._bearer(self.ep.sim_token),
        )
        resp.raise_for_status()
        data: dict[str, Any] = resp.json()
        return data

    def reset_drift(self) -> dict[str, Any]:
        resp = self.client.post(
            f"{self.ep.sim}/v1/drift/reset", headers=self._bearer(self.ep.sim_token)
        )
        resp.raise_for_status()
        data: dict[str, Any] = resp.json()
        return data

    def retrains(self, limit: int = 50) -> list[dict[str, Any]]:
        resp = self.client.get(
            f"{self.ep.orch}/v1/retrains",
            params={"limit": limit},
            headers=self._bearer(self.ep.orch_token),
        )
        resp.raise_for_status()
        data: list[dict[str, Any]] = resp.json()
        return data

    def replay_alert(self, fingerprint: str) -> dict[str, Any]:
        """Send the same firing alert the orchestrator already accepted (dedup check)."""
        payload = {
            "status": "firing",
            "alerts": [
                {
                    "status": "firing",
                    "labels": {"alertname": "ModelDataDriftDetected", "severity": "warning"},
                    "annotations": {},
                    "fingerprint": fingerprint,
                }
            ],
        }
        resp = self.client.post(
            f"{self.ep.orch}/webhook", json=payload, headers=self._bearer(self.ep.orch_token)
        )
        resp.raise_for_status()
        data: dict[str, Any] = resp.json()
        return data

    def dag_runs(self, dag_id: str, limit: int = 25) -> list[dict[str, Any]]:
        resp = self.client.get(
            f"{self.ep.airflow}/api/v1/dags/{dag_id}/dagRuns",
            params={"order_by": "-start_date", "limit": limit},
            auth=self._airflow_auth() or httpx.USE_CLIENT_DEFAULT,
        )
        resp.raise_for_status()
        runs: list[dict[str, Any]] = resp.json().get("dag_runs", [])
        return runs


# --------------------------------------------------------------------------------------
# Modes
# --------------------------------------------------------------------------------------


def run_e2e(
    api: Sentinel,
    evidence: Evidence,
    *,
    drift_type: str,
    amount_multiplier: float,
    poll_s: float,
    detect_timeout_s: float,
    retrain_timeout_s: float,
    reset_after: bool,
    clock: Clock = time.monotonic,
    sleep: Sleep = time.sleep,
) -> Evidence:
    ts = evidence.timestamps
    baseline = api.drift_status()
    evidence.raw["baseline_drift_status"] = baseline
    evidence.raw["baseline_sim_status"] = api.sim_status()
    if baseline.get("alert_active"):
        evidence.notes.append("drift alert already active before injection; aborting")
        evidence.verdict = "aborted_alert_already_active"
        return evidence
    if not evidence.raw["baseline_sim_status"].get("streaming"):
        evidence.notes.append("simulator is not streaming; start it with /v1/stream/start first")
        evidence.verdict = "aborted_simulator_not_streaming"
        return evidence

    try:
        injection = api.inject(drift_type, amount_multiplier)
        evidence.raw["injection"] = injection
        ts["injected"] = str(injection.get("timestamp") or utc_now())

        detected = wait_until(
            lambda: _active_drift_status(api),
            detect_timeout_s,
            poll_s,
            clock,
            sleep,
        )
        if not detected:
            evidence.verdict = "fail_not_detected"
            return evidence
        ts["detected"] = utc_now()
        evidence.raw["drift_status_at_detection"] = detected

        injected_at = str(ts["injected"])
        accepted = wait_until(
            lambda: first_accepted_retrain_after(api.retrains(), injected_at),
            retrain_timeout_s,
            poll_s,
            clock,
            sleep,
        )
        if not accepted:
            evidence.verdict = "fail_no_retrain_triggered"
            return evidence
        ts["retrain_triggered"] = str(accepted["created_at"])
        evidence.raw["accepted_retrain"] = accepted

        # Dedup: replaying the accepted alert's fingerprint must not start another retrain.
        replay = api.replay_alert(str(accepted.get("fingerprint", "")))
        evidence.raw["duplicate_replay"] = replay
        decisions = [r.get("decision") for r in replay.get("results", [])]
        evidence.checks["duplicate_alert_rejected"] = decisions == ["rejected"]

        child = wait_until(
            lambda: _terminal_child_run(api, injected_at),
            retrain_timeout_s,
            poll_s,
            clock,
            sleep,
        )
        if not child:
            evidence.verdict = "fail_retrain_not_finished"
            return evidence
        ts["retrain_finished"] = str(child.get("end_date") or utc_now())
        evidence.raw["retrain_dag_run"] = child
        evidence.checks["retrain_dag_state"] = child.get("state")

        accepted_after = [
            r
            for r in api.retrains()
            if r.get("decision") == "accepted"
            and parse_ts(str(r["created_at"])) >= parse_ts(injected_at)
        ]
        evidence.checks["accepted_retrains_since_injection"] = len(accepted_after)

        ok = (
            evidence.checks["duplicate_alert_rejected"]
            and child.get("state") == "success"
            and len(accepted_after) == 1
        )
        evidence.verdict = "pass" if ok else "fail_checks"
        return evidence
    finally:
        if reset_after:
            try:
                evidence.raw["reset"] = api.reset_drift()
                ts["drift_reset"] = utc_now()
            except httpx.HTTPError as exc:
                evidence.notes.append(f"drift reset failed: {exc!r}")
        evidence.durations_s = {
            "time_to_detect": seconds_between(ts.get("injected"), ts.get("detected")),
            "time_to_trigger": seconds_between(ts.get("injected"), ts.get("retrain_triggered")),
            "time_to_retrain": seconds_between(ts.get("injected"), ts.get("retrain_finished")),
        }


def _active_drift_status(api: Sentinel) -> dict[str, Any] | None:
    status = api.drift_status()
    return status if status.get("alert_active") else None


def _terminal_child_run(api: Sentinel, after: str) -> dict[str, Any] | None:
    run = first_dag_run_after(api.dag_runs(RETRAIN_DAG_ID), after)
    if run and run.get("state") in TERMINAL_DAG_STATES:
        return run
    return None


def run_soak(
    api: Sentinel,
    evidence: Evidence,
    *,
    minutes: float,
    poll_s: float,
    clock: Clock = time.monotonic,
    sleep: Sleep = time.sleep,
) -> Evidence:
    start = utc_now()
    evidence.timestamps["soak_start"] = start
    sim = api.sim_status()
    evidence.raw["sim_status"] = sim
    if any(v for k, v in sim.get("drift", {}).items() if k != "amount_multiplier"):
        evidence.notes.append("simulator has drift enabled; soak must run on stable traffic")
        evidence.verdict = "aborted_drift_enabled"
        return evidence

    samples: list[bool] = []
    deadline = clock() + minutes * 60
    while clock() < deadline:
        try:
            samples.append(bool(api.drift_status().get("alert_active")))
        except httpx.HTTPError as exc:
            evidence.notes.append(f"{utc_now()} poll error: {exc!r}")
        sleep(poll_s)

    evidence.timestamps["soak_end"] = utc_now()
    accepted = [
        r
        for r in api.retrains()
        if r.get("decision") == "accepted" and parse_ts(str(r["created_at"])) >= parse_ts(start)
    ]
    evidence.raw["alert_samples"] = samples
    evidence.checks = {
        "samples": len(samples),
        "alert_active_samples": sum(samples),
        "alert_transitions": count_transitions(samples),
        "accepted_retrains": len(accepted),
    }
    evidence.verdict = (
        "pass"
        if samples and evidence.checks["alert_transitions"] == 0 and not accepted
        else "fail_flapping_or_retrain"
    )
    return evidence


# --------------------------------------------------------------------------------------
# CLI
# --------------------------------------------------------------------------------------


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0] if __doc__ else "")
    parser.add_argument("--sim-url", default="http://127.0.0.1:8090")
    parser.add_argument("--drift-url", default="http://127.0.0.1:8086")
    parser.add_argument("--orch-url", default="http://127.0.0.1:8085")
    parser.add_argument("--airflow-url", default="http://127.0.0.1:8080")
    parser.add_argument("--poll-seconds", type=float, default=15.0)
    parser.add_argument("--out-dir", type=Path, default=Path("results/phase7"))
    sub = parser.add_subparsers(dest="mode", required=True)

    e2e = sub.add_parser("e2e", help="inject drift and time detection + retraining")
    e2e.add_argument(
        "--drift-type",
        choices=["covariate_shift", "new_category_rate", "concept_drift"],
        default="covariate_shift",
    )
    e2e.add_argument("--amount-multiplier", type=float, default=12.0)
    e2e.add_argument("--detect-timeout-minutes", type=float, default=60.0)
    e2e.add_argument("--retrain-timeout-minutes", type=float, default=60.0)
    e2e.add_argument("--no-reset", action="store_true", help="leave drift injected afterwards")

    soak = sub.add_parser("soak", help="stable traffic; count alert flapping")
    soak.add_argument("--minutes", type=float, default=120.0)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    ep = Endpoints(
        sim=args.sim_url.rstrip("/"),
        drift=args.drift_url.rstrip("/"),
        orch=args.orch_url.rstrip("/"),
        airflow=args.airflow_url.rstrip("/"),
        sim_token=os.environ.get("SENTINEL_SIM_TOKEN", ""),
        orch_token=os.environ.get("SENTINEL_ORCH_TOKEN", ""),
        airflow_user=os.environ.get("AIRFLOW_USERNAME", ""),
        airflow_password=os.environ.get("AIRFLOW_PASSWORD", ""),
    )
    params = {k: (str(v) if isinstance(v, Path) else v) for k, v in vars(args).items()}
    evidence = Evidence(
        mode=args.mode,
        started_at=utc_now(),
        git_sha=git_sha(),
        host=host_info(),
        params=params,
    )
    with httpx.Client(timeout=15.0) as client:
        api = Sentinel(ep, client)
        if args.mode == "e2e":
            run_e2e(
                api,
                evidence,
                drift_type=args.drift_type,
                amount_multiplier=args.amount_multiplier,
                poll_s=args.poll_seconds,
                detect_timeout_s=args.detect_timeout_minutes * 60,
                retrain_timeout_s=args.retrain_timeout_minutes * 60,
                reset_after=not args.no_reset,
            )
        else:
            run_soak(api, evidence, minutes=args.minutes, poll_s=args.poll_seconds)

    path = write_evidence(evidence, args.out_dir)
    print(json.dumps({"verdict": evidence.verdict, "durations_s": evidence.durations_s}))
    print(f"evidence written to {path}")
    return 0 if evidence.verdict == "pass" else 1


if __name__ == "__main__":
    sys.exit(main())
