"""Unit tests for Phase 8 rollout evidence parsing and verdict logic."""

from datetime import UTC, datetime
from typing import Any

import pytest

from scripts import rollout_evidence as revidence

START = datetime(2026, 12, 10, 10, 0, tzinfo=UTC)


class FakeClock:
    def __init__(self) -> None:
        self.value = 0.0

    def __call__(self) -> float:
        return self.value

    def sleep(self, seconds: float) -> None:
        self.value += seconds


def make_snapshot(
    phase: str,
    *,
    stable_hash: str = "hash-6",
    current_hash: str = "hash-7",
    stable_weight: int = 95,
    canary_weight: int = 5,
    analysis_phase: str = "Running",
    analysis_completed_at: str | None = None,
) -> dict[str, Any]:
    return {
        "rollout": {
            "metadata": {"generation": 2},
            "status": {
                "observedGeneration": 2,
                "phase": phase,
                "stableRS": stable_hash,
                "currentPodHash": current_hash,
                "conditions": [],
            },
        },
        "deployment": {},
        "configured_model_version": "7",
        "analysis_runs": {
            "items": [
                {
                    "metadata": {"name": "inference-analysis-1"},
                    "status": {
                        "phase": analysis_phase,
                        "startedAt": "2026-12-10T10:02:00Z",
                        "completedAt": analysis_completed_at,
                        "metricResults": [],
                    },
                }
            ]
        },
        "events": {
            "items": [
                {
                    "eventTime": "2026-12-10T10:03:00Z",
                    "reason": "RolloutAborted",
                    "message": "Analysis failed",
                    "involvedObject": {"kind": "Rollout", "name": "inference-api"},
                }
            ]
        },
        "traefik_service": {
            "spec": {
                "weighted": {
                    "services": [
                        {"name": revidence.STABLE_SERVICE, "weight": stable_weight},
                        {"name": revidence.CANARY_SERVICE, "weight": canary_weight},
                    ]
                }
            }
        },
    }


def test_parse_timestamp_requires_timezone_and_normalizes_utc() -> None:
    assert revidence.parse_timestamp("2026-12-10T10:00:00Z") == START
    with pytest.raises(ValueError, match="timezone"):
        revidence.parse_timestamp("2026-12-10T10:00:00")


def test_configured_model_version_resolves_generated_configmap() -> None:
    deployment = {
        "spec": {
            "template": {
                "spec": {
                    "containers": [
                        {
                            "env": [
                                {
                                    "name": "SENTINEL_MODEL_VERSION",
                                    "valueFrom": {
                                        "configMapKeyRef": {
                                            "name": "inference-model-release-abcd",
                                            "key": "SENTINEL_MODEL_VERSION",
                                        }
                                    },
                                }
                            ]
                        }
                    ]
                }
            }
        }
    }

    version = revidence.configured_model_version(
        deployment,
        lambda name: {"metadata": {"name": name}, "data": {"SENTINEL_MODEL_VERSION": "7"}},
    )

    assert version == "7"


def test_traefik_weights_and_event_timestamp_are_extracted() -> None:
    snap = make_snapshot("Degraded", stable_weight=100, canary_weight=0)

    assert revidence.traefik_weights(snap["traefik_service"]) == {
        revidence.STABLE_SERVICE: 100,
        revidence.CANARY_SERVICE: 0,
    }
    assert revidence.event_summary(snap["events"])[0]["time"] == "2026-12-10T10:03:00Z"


def test_analysis_failure_timestamp_is_filtered_to_this_run() -> None:
    summaries = revidence.analysis_summary(
        {
            "items": [
                {
                    "metadata": {"name": "old"},
                    "status": {"phase": "Failed", "startedAt": "2026-12-10T09:59:00Z"},
                },
                {
                    "metadata": {"name": "candidate"},
                    "status": {
                        "phase": "Failed",
                        "startedAt": "2026-12-10T10:02:00Z",
                        "completedAt": "2026-12-10T10:04:00Z",
                    },
                },
            ]
        },
        START,
    )

    assert [run["name"] for run in summaries] == ["candidate"]
    assert revidence.failed_analysis_time(summaries) == "2026-12-10T10:04:00Z"


def test_healthy_candidate_is_recorded_as_promoted() -> None:
    clock = FakeClock()
    samples = iter(
        [
            make_snapshot("Progressing"),
            make_snapshot("Healthy", stable_hash="hash-7", current_hash="hash-7"),
        ]
    )

    evidence = revidence.observe(
        started_at=START,
        candidate_version="7",
        expected="promoted",
        interval=5,
        timeout=30,
        get_snapshot=lambda: next(samples),
        clock=clock,
        sleep=clock.sleep,
        now=lambda: datetime(2026, 12, 10, 10, 5, tzinfo=UTC),
    )

    assert evidence["verdict"] == "passed"
    assert evidence["terminal_phase"] == "Healthy"
    assert evidence["final_traffic_weights"][revidence.STABLE_SERVICE] == 95


def test_degraded_candidate_requires_stable_route_and_measures_from_analysis_failure() -> None:
    clock = FakeClock()
    samples = iter(
        [
            make_snapshot("Progressing", analysis_phase="Running"),
            make_snapshot(
                "Degraded",
                stable_weight=100,
                canary_weight=0,
                analysis_phase="Failed",
                analysis_completed_at="2026-12-10T10:04:00Z",
            ),
        ]
    )

    evidence = revidence.observe(
        started_at=START,
        candidate_version="7",
        expected="rolled-back",
        interval=5,
        timeout=30,
        get_snapshot=lambda: next(samples),
        clock=clock,
        sleep=clock.sleep,
        now=lambda: datetime(2026, 12, 10, 10, 5, tzinfo=UTC),
    )

    assert evidence["verdict"] == "passed"
    assert evidence["terminal_phase"] == "Degraded"
    assert evidence["rollback_seconds_from_failed_analysis"] == 60.0


def test_degraded_phase_does_not_pass_until_traffic_is_restored() -> None:
    clock = FakeClock()
    not_restored = make_snapshot("Degraded", stable_weight=95, canary_weight=5)

    evidence = revidence.observe(
        started_at=START,
        candidate_version="7",
        expected="rolled-back",
        interval=5,
        timeout=10,
        get_snapshot=lambda: not_restored,
        clock=clock,
        sleep=clock.sleep,
    )

    assert evidence["verdict"] == "incomplete"
    assert evidence["terminal_phase"] == "TimedOut"


def test_reverted_desired_version_still_records_completed_rollback() -> None:
    clock = FakeClock()
    reverted = make_snapshot(
        "Healthy",
        stable_hash="hash-6",
        current_hash="hash-6",
        stable_weight=100,
        canary_weight=0,
        analysis_phase="Failed",
        analysis_completed_at="2026-12-10T10:04:00Z",
    )
    reverted["configured_model_version"] = "6"
    samples = iter([make_snapshot("Progressing"), reverted])

    evidence = revidence.observe(
        started_at=START,
        candidate_version="7",
        expected="rolled-back",
        interval=5,
        timeout=30,
        get_snapshot=lambda: next(samples),
        clock=clock,
        sleep=clock.sleep,
        now=lambda: datetime(2026, 12, 10, 10, 5, tzinfo=UTC),
    )

    assert evidence["verdict"] == "passed"
    assert evidence["terminal_phase"] == "Healthy"
    assert evidence["candidate_observed"] is True
    assert evidence["rollback_seconds_from_failed_analysis"] == 60.0


def test_invalid_expected_outcome_is_rejected() -> None:
    with pytest.raises(ValueError, match="expected must"):
        revidence.observe(
            started_at=START,
            candidate_version="7",
            expected="healthy",
            interval=1,
            timeout=1,
        )
