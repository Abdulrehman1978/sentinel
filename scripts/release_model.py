#!/usr/bin/env python3
"""scripts/release_model.py

Model release automation for Phase 8 (ADR-0025, ADR-0027). It never touches the cluster: it
opens a GitHub pull request that changes one line,
``infra/k8s/overlays/dev/model-release.env`` (``SENTINEL_MODEL_VERSION=<N>``). After CI passes,
the guarded ``model-release-automerge`` workflow merges it; Argo CD syncs; Argo Rollouts runs the
canary.

    # release version 7 (checks MLflow first when MLFLOW_TRACKING_URI is set)
    GITHUB_TOKEN=... uv run python scripts/release_model.py release --version 7
    # put Git back after an aborted canary (empty = serve by alias)
    GITHUB_TOKEN=... uv run python scripts/release_model.py revert --to-version 6
    GITHUB_TOKEN=... uv run python scripts/release_model.py revert --to-alias
    # see what would happen
    uv run python scripts/release_model.py release --version 7 --dry-run

It uses the GitHub REST API rather than ``git`` so it can run inside an Airflow task pod.
``GITHUB_TOKEN`` must be a fine-grained token limited to this repository with "Contents: write"
and "Pull requests: write"; it is read from the environment only and never logged.
"""

from __future__ import annotations

import argparse
import base64
import json
import os
import re
import sys
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

import httpx

RELEASE_FILE = "infra/k8s/overlays/dev/model-release.env"
RELEASE_LABEL = "model-release"
BRANCH_PREFIX = "release/model-"
DEFAULT_REPO = "Abdulrehman1978/sentinel"
ENV_LINE = re.compile(r"^SENTINEL_MODEL_VERSION=([1-9][0-9]*)?\n?$")


class ReleaseError(RuntimeError):
    """Release refused or GitHub rejected a step."""


# --------------------------------------------------------------------------------------
# Pure helpers
# --------------------------------------------------------------------------------------


def render_release_env(version: str | None) -> str:
    """The whole file. ``None`` means serve by alias (empty value)."""
    if version is not None and not re.fullmatch(r"[1-9][0-9]*", version):
        raise ReleaseError(f"version must be a positive integer, got {version!r}")
    return f"SENTINEL_MODEL_VERSION={version or ''}\n"


def parse_release_env(text: str) -> str | None:
    """Pinned version from the file, or None for alias mode. Rejects anything unexpected."""
    match = ENV_LINE.fullmatch(text)
    if not match:
        raise ReleaseError(f"{RELEASE_FILE} has unexpected content: {text!r}")
    return match.group(1)


def branch_name(kind: str, version: str | None, now: datetime) -> str:
    target = f"v{version}" if version else "alias"
    return f"{BRANCH_PREFIX}{kind}-{target}-{now.strftime('%Y%m%dT%H%M%SZ')}"


def pr_text(kind: str, current: str | None, target: str | None, reason: str) -> tuple[str, str]:
    cur = f"v{current}" if current else "alias (`champion`)"
    tgt = f"v{target}" if target else "alias (`champion`)"
    if kind == "release":
        title = f"release(model): serve {tgt}"
    else:
        title = f"revert(model): serve {tgt} again"
    body = (
        f"Automated model {kind} (ADR-0027).\n\n"
        f"- Change: `{RELEASE_FILE}`: {cur} → **{tgt}**\n"
        f"- Reason: {reason}\n\n"
        "Argo CD will sync this after merge, and Argo Rollouts runs the canary "
        "(5% → 25% → 50% → 100%) with automated analysis. "
        f"This PR is merged by `model-release-automerge` only if it changes `{RELEASE_FILE}` "
        "alone and CI is green."
    )
    return title, body


# --------------------------------------------------------------------------------------
# GitHub API
# --------------------------------------------------------------------------------------


@dataclass
class GitHub:
    client: httpx.Client
    repo: str

    def _check(self, resp: httpx.Response, what: str) -> Any:
        if resp.status_code >= 400:
            raise ReleaseError(f"GitHub {what} failed: HTTP {resp.status_code} {resp.text[:300]}")
        return resp.json() if resp.content else None

    def branch_sha(self, branch: str) -> str:
        data = self._check(self.client.get(f"/repos/{self.repo}/git/ref/heads/{branch}"), "get ref")
        return str(data["object"]["sha"])

    def read_file(self, path: str, ref: str) -> tuple[str, str]:
        data = self._check(
            self.client.get(f"/repos/{self.repo}/contents/{path}", params={"ref": ref}),
            "read file",
        )
        return base64.b64decode(data["content"]).decode("utf-8"), str(data["sha"])

    def create_branch(self, name: str, sha: str) -> None:
        self._check(
            self.client.post(
                f"/repos/{self.repo}/git/refs", json={"ref": f"refs/heads/{name}", "sha": sha}
            ),
            "create branch",
        )

    def write_file(self, path: str, content: str, file_sha: str, branch: str, msg: str) -> None:
        self._check(
            self.client.put(
                f"/repos/{self.repo}/contents/{path}",
                json={
                    "message": msg,
                    "content": base64.b64encode(content.encode("utf-8")).decode("ascii"),
                    "sha": file_sha,
                    "branch": branch,
                },
            ),
            "write file",
        )

    def open_pr(self, head: str, base: str, title: str, body: str) -> dict[str, Any]:
        data: dict[str, Any] = self._check(
            self.client.post(
                f"/repos/{self.repo}/pulls",
                json={"title": title, "head": head, "base": base, "body": body},
            ),
            "open PR",
        )
        return data

    def add_label(self, number: int, label: str) -> None:
        self._check(
            self.client.post(
                f"/repos/{self.repo}/issues/{number}/labels", json={"labels": [label]}
            ),
            "add label",
        )


def propose(
    gh: GitHub,
    *,
    kind: str,
    target: str | None,
    reason: str,
    base: str = "main",
    dry_run: bool = False,
    now: datetime | None = None,
) -> dict[str, Any]:
    """Open a release/revert PR that sets the pinned version to ``target``."""
    now = now or datetime.now(UTC)
    current_text, file_sha = gh.read_file(RELEASE_FILE, base)
    current = parse_release_env(current_text)
    if current == target:
        raise ReleaseError(f"{RELEASE_FILE} already pins {target or 'the alias'}; nothing to do")
    new_text = render_release_env(target)
    branch = branch_name(kind, target, now)
    title, body = pr_text(kind, current, target, reason)
    plan = {"kind": kind, "current": current, "target": target, "branch": branch, "title": title}
    if dry_run:
        return {**plan, "dry_run": True}

    gh.create_branch(branch, gh.branch_sha(base))
    gh.write_file(RELEASE_FILE, new_text, file_sha, branch, title)
    pr = gh.open_pr(branch, base, title, body)
    gh.add_label(int(pr["number"]), RELEASE_LABEL)
    return {**plan, "pr_number": pr["number"], "pr_url": pr.get("html_url")}


# --------------------------------------------------------------------------------------
# MLflow guard (optional)
# --------------------------------------------------------------------------------------


def check_registry(version: str, model_name: str, allow_bad: bool) -> dict[str, str]:
    """Refuse to release a version that is missing or tagged as a deliberately bad model."""
    from mlflow.tracking import MlflowClient

    mv = MlflowClient().get_model_version(model_name, version)
    tags = dict(mv.tags or {})
    if tags.get("sentinel.bad_model") and not allow_bad:
        raise ReleaseError(
            f"v{version} is tagged sentinel.bad_model={tags['sentinel.bad_model']}; "
            "pass --allow-bad-model only for Phase 8 rollback evidence runs"
        )
    return tags


# --------------------------------------------------------------------------------------
# CLI
# --------------------------------------------------------------------------------------


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Open a model release/revert PR (ADR-0027)")
    parser.add_argument("--repo", default=DEFAULT_REPO)
    parser.add_argument("--base", default="main")
    parser.add_argument("--dry-run", action="store_true")
    sub = parser.add_subparsers(dest="command", required=True)

    rel = sub.add_parser("release", help="pin a new model version")
    rel.add_argument("--version", required=True)
    rel.add_argument("--reason", default="gates passed")
    rel.add_argument("--model-name", default="sentinel-fraud-model")
    rel.add_argument("--allow-bad-model", action="store_true")

    rev = sub.add_parser("revert", help="restore the previous pin after an aborted canary")
    target = rev.add_mutually_exclusive_group(required=True)
    target.add_argument("--to-version")
    target.add_argument("--to-alias", action="store_true")
    rev.add_argument("--reason", default="canary aborted by Argo Rollouts analysis")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    token = os.environ.get("GITHUB_TOKEN", "")
    if not token and not args.dry_run:
        print("GITHUB_TOKEN is not set", file=sys.stderr)
        return 2

    if args.command == "release":
        kind, target = "release", args.version
        render_release_env(target)  # validate early
        if os.environ.get("MLFLOW_TRACKING_URI"):
            check_registry(target, args.model_name, args.allow_bad_model)
    else:
        kind, target = "revert", (None if args.to_alias else args.to_version)
        render_release_env(target)

    headers = {
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": "sentinel-release-bot",
    }
    if token:
        headers["Authorization"] = f"Bearer {token}"
    with httpx.Client(base_url="https://api.github.com", headers=headers, timeout=20.0) as client:
        result = propose(
            GitHub(client, args.repo),
            kind=kind,
            target=target,
            reason=args.reason,
            base=args.base,
            dry_run=args.dry_run,
        )
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except ReleaseError as exc:
        print(f"release refused: {exc}", file=sys.stderr)
        sys.exit(1)
