"""Unit tests for scripts/phase7_evidence.py (pure helpers and mode logic with fakes)."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from types import ModuleType
from typing import Any

import httpx
import pytest

SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "phase7_evidence.py"


def _load() -> ModuleType:
    spec = importlib.util.spec_from_file_location("phase7_evidence", SCRIPT)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules["phase7_evidence"] = module
    spec.loader.exec_module(module)
    return module


pe = _load()


class FakeClock:
    """Deterministic monotonic clock; sleep advances time instead of waiting."""

    def __init__(self) -> None:
        self.now = 0.0

    def __call__(self) -> float:
        return self.now

    def sleep(self, seconds: float) -> None:
        self.now += seconds


def _evidence(mode: str = "e2e") -> Any:
    return pe.Evidence(
        mode=mode, started_at="2026-12-07T10:00:00+00:00", git_sha="t", host={}, params={}
    )


# ---------------------------------------------------------------- pure helpers


def test_seconds_between_handles_z_suffix_and_offsets() -> None:
    assert pe.seconds_between("2026-12-07T10:00:00Z", "2026-12-07T10:05:30+00:00") == 330.0
    assert pe.seconds_between(None, "2026-12-07T10:00:00Z") is None


def test_parse_ts_treats_naive_as_utc() -> None:
    assert pe.parse_ts("2026-12-07T10:00:00") == pe.parse_ts("2026-12-07T10:00:00+00:00")


def test_first_accepted_retrain_after_ignores_rejected_and_older_rows() -> None:
    rows = [
        {"decision": "accepted", "created_at": "2026-12-07T09:59:00+00:00", "id": 1},
        {"decision": "rejected", "created_at": "2026-12-07T10:01:00+00:00", "id": 2},
        {"decision": "accepted", "created_at": "2026-12-07T10:03:00+00:00", "id": 3},
        {"decision": "accepted", "created_at": "2026-12-07T10:02:00+00:00", "id": 4},
    ]
    found = pe.first_accepted_retrain_after(rows, "2026-12-07T10:00:00Z")
    assert found is not None and found["id"] == 4
    assert pe.first_accepted_retrain_after(rows, "2026-12-07T11:00:00Z") is None


def test_first_dag_run_after_uses_start_or_logical_date() -> None:
    runs = [
        {"dag_run_id": "old", "start_date": "2026-12-07T09:00:00+00:00"},
        {"dag_run_id": "queued", "start_date": None, "logical_date": "2026-12-07T10:04:00+00:00"},
        {"dag_run_id": "new", "start_date": "2026-12-07T10:02:00+00:00"},
    ]
    found = pe.first_dag_run_after(runs, "2026-12-07T10:00:00Z")
    assert found is not None and found["dag_run_id"] == "new"


def test_count_transitions() -> None:
    assert pe.count_transitions([]) == 0
    assert pe.count_transitions([False, False, False]) == 0
    assert pe.count_transitions([False, True, True, False]) == 2


def test_wait_until_returns_value_and_times_out() -> None:
    clock = FakeClock()
    answers = iter([None, None, "ok"])
    assert pe.wait_until(lambda: next(answers), 60, 10, clock, clock.sleep) == "ok"
    assert clock.now == 20

    clock = FakeClock()
    assert pe.wait_until(lambda: None, 30, 10, clock, clock.sleep) is None
    assert clock.now == 30


def test_wait_until_treats_http_errors_as_not_ready() -> None:
    clock = FakeClock()
    calls = {"n": 0}

    def probe() -> str | None:
        calls["n"] += 1
        if calls["n"] == 1:
            raise httpx.ConnectError("port-forward dropped")
        return "ok"

    assert pe.wait_until(probe, 60, 5, clock, clock.sleep) == "ok"


# ---------------------------------------------------------------- e2e with a fake API

INJECTED = "2026-12-07T10:00:00+00:00"


class FakeApi:
    """Scripted stand-in for the Sentinel HTTP wrapper."""

    def __init__(self, *, detect_after_polls: int = 2, child_state: str = "success") -> None:
        self.detect_after_polls = detect_after_polls
        self.child_state = child_state
        self.drift_polls = 0
        self.injected = False
        self.reset_called = False
        self.audit: list[dict[str, Any]] = []
        self.replays: list[str] = []

    def drift_status(self) -> dict[str, Any]:
        if self.injected:
            self.drift_polls += 1
        active = self.injected and self.drift_polls >= self.detect_after_polls
        if active and not self.audit:
            self.audit.append(
                {
                    "decision": "accepted",
                    "created_at": "2026-12-07T10:20:00+00:00",
                    "fingerprint": "fp-1",
                    "dag_run_id": "sentinel_x",
                }
            )
        return {"alert_active": active, "consecutive_drifted_windows": 3}

    def sim_status(self) -> dict[str, Any]:
        return {"streaming": True, "drift": {"covariate_shift": False}}

    def inject(self, drift_type: str, amount_multiplier: float) -> dict[str, Any]:
        self.injected = True
        return {"timestamp": INJECTED, "drift_type": drift_type}

    def reset_drift(self) -> dict[str, Any]:
        self.reset_called = True
        return {"drift_type": "reset"}

    def retrains(self, limit: int = 50) -> list[dict[str, Any]]:
        return list(self.audit)

    def replay_alert(self, fingerprint: str) -> dict[str, Any]:
        self.replays.append(fingerprint)
        self.audit.append(
            {
                "decision": "rejected",
                "created_at": "2026-12-07T10:21:00+00:00",
                "fingerprint": fingerprint,
                "reason": f"duplicate_fingerprint:{fingerprint}",
            }
        )
        return {"processed": 1, "results": [{"decision": "rejected"}]}

    def dag_runs(self, dag_id: str, limit: int = 25) -> list[dict[str, Any]]:
        assert dag_id == pe.RETRAIN_DAG_ID
        return [
            {
                "dag_run_id": "triggered__1",
                "start_date": "2026-12-07T10:20:30+00:00",
                "end_date": "2026-12-07T10:31:00+00:00",
                "state": self.child_state,
            }
        ]


def _run_e2e(api: FakeApi) -> Any:
    clock = FakeClock()
    return pe.run_e2e(
        api,
        _evidence(),
        drift_type="covariate_shift",
        amount_multiplier=12.0,
        poll_s=15,
        detect_timeout_s=600,
        retrain_timeout_s=600,
        reset_after=True,
        clock=clock,
        sleep=clock.sleep,
    )


def test_e2e_pass_records_durations_and_dedup() -> None:
    api = FakeApi()
    ev = _run_e2e(api)
    assert ev.verdict == "pass"
    assert ev.checks["duplicate_alert_rejected"] is True
    assert ev.checks["accepted_retrains_since_injection"] == 1
    assert api.replays == ["fp-1"]
    assert api.reset_called is True
    assert ev.durations_s["time_to_trigger"] == 1200.0
    assert ev.durations_s["time_to_retrain"] == 1860.0
    assert ev.durations_s["time_to_detect"] is not None


def test_e2e_failed_retrain_dag_fails_verdict() -> None:
    ev = _run_e2e(FakeApi(child_state="failed"))
    assert ev.verdict == "fail_checks"
    assert ev.checks["retrain_dag_state"] == "failed"


def test_e2e_not_detected_still_resets_drift() -> None:
    api = FakeApi(detect_after_polls=10_000)
    ev = _run_e2e(api)
    assert ev.verdict == "fail_not_detected"
    assert api.reset_called is True
    assert ev.durations_s["time_to_detect"] is None


def test_e2e_aborts_when_alert_already_active() -> None:
    api = FakeApi()
    api.injected = True
    api.drift_polls = 99
    ev = _run_e2e(api)
    assert ev.verdict == "aborted_alert_already_active"


# ---------------------------------------------------------------- soak


class SoakApi(FakeApi):
    def __init__(self, pattern: list[bool], retrain: bool = False) -> None:
        super().__init__()
        self.pattern = pattern
        self.i = 0
        self.retrain = retrain

    def drift_status(self) -> dict[str, Any]:
        value = self.pattern[min(self.i, len(self.pattern) - 1)]
        self.i += 1
        return {"alert_active": value}

    def retrains(self, limit: int = 50) -> list[dict[str, Any]]:
        if not self.retrain:
            return []
        return [{"decision": "accepted", "created_at": "2999-01-01T00:00:00+00:00"}]


@pytest.mark.parametrize(
    ("pattern", "retrain", "verdict"),
    [
        ([False] * 10, False, "pass"),
        ([False, True, False, False], False, "fail_flapping_or_retrain"),
        ([False] * 10, True, "fail_flapping_or_retrain"),
    ],
)
def test_soak_verdicts(pattern: list[bool], retrain: bool, verdict: str) -> None:
    clock = FakeClock()
    ev = pe.run_soak(
        SoakApi(pattern, retrain),
        _evidence("soak"),
        minutes=1,
        poll_s=6,
        clock=clock,
        sleep=clock.sleep,
    )
    assert ev.verdict == verdict
    assert ev.checks["samples"] == 10


def test_soak_aborts_when_drift_enabled() -> None:
    api = SoakApi([False])
    api.sim_status = lambda: {"drift": {"covariate_shift": True}}  # type: ignore[method-assign]
    ev = pe.run_soak(api, _evidence("soak"), minutes=1, poll_s=6)
    assert ev.verdict == "aborted_drift_enabled"


def test_write_evidence_creates_json(tmp_path: Path) -> None:
    path = pe.write_evidence(_evidence(), tmp_path / "phase7")
    assert path.exists() and path.suffix == ".json"
    assert '"mode": "e2e"' in path.read_text(encoding="utf-8")


def test_cli_parses_e2e_defaults() -> None:
    args = pe.build_parser().parse_args(["e2e"])
    assert args.drift_type == "covariate_shift"
    assert args.detect_timeout_minutes == 60.0
