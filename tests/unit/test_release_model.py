"""Tests for scripts/release_model.py using an in-memory fake GitHub API."""

from __future__ import annotations

import base64
import importlib.util
import json
import sys
from datetime import UTC, datetime
from pathlib import Path
from types import ModuleType
from typing import Any

import httpx
import pytest

SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "release_model.py"
REPO_ROOT = Path(__file__).resolve().parents[2]


def _load() -> ModuleType:
    spec = importlib.util.spec_from_file_location("release_model", SCRIPT)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules["release_model"] = module
    spec.loader.exec_module(module)
    return module


rm = _load()
NOW = datetime(2026, 12, 7, 12, 0, 0, tzinfo=UTC)


class FakeGitHub:
    """Minimal stateful stand-in for the GitHub REST endpoints the script uses."""

    def __init__(self, file_text: str, fail: str | None = None) -> None:
        self.files = {"main": file_text}
        self.calls: list[tuple[str, str]] = []
        self.pr_body: dict[str, Any] = {}
        self.labels: list[str] = []
        self.fail = fail

    def handler(self, request: httpx.Request) -> httpx.Response:
        path, method = request.url.path, request.method
        self.calls.append((method, path))
        if self.fail and self.fail in path:
            return httpx.Response(422, json={"message": "Validation Failed"})
        if method == "GET" and path.endswith("/git/ref/heads/main"):
            return httpx.Response(200, json={"object": {"sha": "base-sha"}})
        if method == "GET" and "/contents/" in path:
            ref = request.url.params["ref"]
            content = base64.b64encode(self.files[ref].encode()).decode()
            return httpx.Response(200, json={"content": content, "sha": "file-sha"})
        if method == "POST" and path.endswith("/git/refs"):
            body = json.loads(request.content)
            assert body["sha"] == "base-sha"
            self.files[body["ref"].removeprefix("refs/heads/")] = self.files["main"]
            return httpx.Response(201, json={})
        if method == "PUT" and "/contents/" in path:
            body = json.loads(request.content)
            assert body["sha"] == "file-sha"
            self.files[body["branch"]] = base64.b64decode(body["content"]).decode()
            return httpx.Response(200, json={})
        if method == "POST" and path.endswith("/pulls"):
            self.pr_body = json.loads(request.content)
            return httpx.Response(201, json={"number": 52, "html_url": "https://x/pull/52"})
        if method == "POST" and path.endswith("/issues/52/labels"):
            self.labels = json.loads(request.content)["labels"]
            return httpx.Response(200, json=[])
        return httpx.Response(404, json={"message": f"unexpected {method} {path}"})


def _gh(fake: FakeGitHub) -> Any:
    client = httpx.Client(
        base_url="https://api.github.com", transport=httpx.MockTransport(fake.handler)
    )
    return rm.GitHub(client, "owner/sentinel")


# ------------------------------------------------------------------ pure helpers


def test_render_and_parse_round_trip() -> None:
    assert rm.render_release_env("7") == "SENTINEL_MODEL_VERSION=7\n"
    assert rm.render_release_env(None) == "SENTINEL_MODEL_VERSION=\n"
    assert rm.parse_release_env("SENTINEL_MODEL_VERSION=7\n") == "7"
    assert rm.parse_release_env("SENTINEL_MODEL_VERSION=\n") is None


@pytest.mark.parametrize("bad", ["0", "07", "-1", "v7", "7; rm -rf /", ""])
def test_render_rejects_bad_versions(bad: str) -> None:
    with pytest.raises(rm.ReleaseError):
        rm.render_release_env(bad)


@pytest.mark.parametrize(
    "text",
    ["SENTINEL_MODEL_VERSION=7\nEXTRA=1\n", "OTHER=7\n", "SENTINEL_MODEL_VERSION=abc\n", ""],
)
def test_parse_rejects_unexpected_content(text: str) -> None:
    with pytest.raises(rm.ReleaseError):
        rm.parse_release_env(text)


def test_committed_release_file_is_valid_and_unpinned() -> None:
    """The repo's file must parse, and start in alias mode (no behaviour change)."""
    text = (REPO_ROOT / rm.RELEASE_FILE).read_text(encoding="utf-8")
    assert rm.parse_release_env(text) is None


def test_branch_name_and_pr_text() -> None:
    assert rm.branch_name("release", "7", NOW) == "release/model-release-v7-20261207T120000Z"
    assert rm.branch_name("revert", None, NOW) == "release/model-revert-alias-20261207T120000Z"
    title, body = rm.pr_text("release", None, "7", "gates passed")
    assert title == "release(model): serve v7"
    assert "alias (`champion`) → **v7**" in body


# ------------------------------------------------------------------ propose()


def test_release_opens_labelled_pr_changing_only_the_release_file() -> None:
    fake = FakeGitHub("SENTINEL_MODEL_VERSION=\n")
    result = rm.propose(_gh(fake), kind="release", target="7", reason="gates passed", now=NOW)

    branch = "release/model-release-v7-20261207T120000Z"
    assert result["pr_number"] == 52 and result["branch"] == branch
    assert fake.files[branch] == "SENTINEL_MODEL_VERSION=7\n"
    assert fake.files["main"] == "SENTINEL_MODEL_VERSION=\n"  # main untouched
    assert fake.pr_body["head"] == branch and fake.pr_body["base"] == "main"
    assert fake.labels == ["model-release"]
    writes = [c for c in fake.calls if c[0] == "PUT"]
    assert writes == [("PUT", f"/repos/owner/sentinel/contents/{rm.RELEASE_FILE}")]


def test_revert_to_alias() -> None:
    fake = FakeGitHub("SENTINEL_MODEL_VERSION=9\n")
    result = rm.propose(_gh(fake), kind="revert", target=None, reason="aborted", now=NOW)
    assert result["current"] == "9" and result["target"] is None
    assert fake.files[result["branch"]] == "SENTINEL_MODEL_VERSION=\n"
    assert fake.pr_body["title"] == "revert(model): serve alias (`champion`) again"


def test_dry_run_makes_no_writes() -> None:
    fake = FakeGitHub("SENTINEL_MODEL_VERSION=6\n")
    result = rm.propose(_gh(fake), kind="release", target="7", reason="r", dry_run=True, now=NOW)
    assert result["dry_run"] is True and result["current"] == "6"
    assert all(method == "GET" for method, _ in fake.calls)


def test_same_version_is_refused() -> None:
    fake = FakeGitHub("SENTINEL_MODEL_VERSION=7\n")
    with pytest.raises(rm.ReleaseError, match="already pins"):
        rm.propose(_gh(fake), kind="release", target="7", reason="r", now=NOW)


def test_github_error_is_reported_and_stops() -> None:
    fake = FakeGitHub("SENTINEL_MODEL_VERSION=\n", fail="/pulls")
    with pytest.raises(rm.ReleaseError, match="open PR failed: HTTP 422"):
        rm.propose(_gh(fake), kind="release", target="7", reason="r", now=NOW)
    assert not fake.labels


# ------------------------------------------------------------------ registry guard + CLI


class _MV:
    def __init__(self, tags: dict[str, str]) -> None:
        self.tags = tags


def test_registry_guard_blocks_bad_models(monkeypatch: pytest.MonkeyPatch) -> None:
    import mlflow.tracking

    class Client:
        def get_model_version(self, name: str, version: str) -> _MV:
            return _MV({"sentinel.bad_model": "slow"} if version == "8" else {})

    monkeypatch.setattr(mlflow.tracking, "MlflowClient", Client)
    assert rm.check_registry("7", "m", allow_bad=False) == {}
    with pytest.raises(rm.ReleaseError, match="bad_model=slow"):
        rm.check_registry("8", "m", allow_bad=False)
    assert rm.check_registry("8", "m", allow_bad=True)["sentinel.bad_model"] == "slow"


def test_cli_requires_token_unless_dry_run(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("GITHUB_TOKEN", raising=False)
    assert rm.main(["release", "--version", "7"]) == 2


def test_cli_rejects_invalid_version_before_any_network(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GITHUB_TOKEN", "not-used")
    monkeypatch.delenv("MLFLOW_TRACKING_URI", raising=False)
    with pytest.raises(rm.ReleaseError):
        rm.main(["release", "--version", "seven"])
