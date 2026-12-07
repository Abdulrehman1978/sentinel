# ADR 0027: Model Release Automation through Guarded Release PRs

## Status
Accepted (Phase 8 plan, option A, approved 2026-12-07)

## Context
ADR-0025 made the serving model version part of the pod template (`SENTINEL_MODEL_VERSION`). Something must now
change that value when a candidate passes the promotion gates, without breaking GitOps (ADR-0013: the cluster
state comes only from Git), and without a person in the loop (AGENTS.md §3: drift → retrain → canary → promote or
roll back, with no human action).

## Options Considered
1. **Airflow patches the Rollout directly** (`kubectl patch`). Simple, but Argo CD would see drift and revert it
   (self-heal), or the cluster would silently diverge from Git. Not defensible.
2. **Manual release.** No credentials needed, but the loop isn't closed.
3. **Release PRs with a guarded auto-merge (chosen).** A script opens a PR that changes one line; a GitHub
   Actions workflow merges it only when strict guards and CI pass; Argo CD syncs it like any other change.

## Decision
### Where the version lives
- `infra/k8s/overlays/dev/model-release.env` contains exactly one line: `SENTINEL_MODEL_VERSION=<N>` (empty means
  serve by alias, which is the starting state, so this change has no runtime effect).
- A kustomize `configMapGenerator` turns it into `inference-model-release-<hash>`. The inference API reads the key
  through `configMapKeyRef` (`optional: true`). A new version changes the hash, so the pod template changes and
  Argo Rollouts starts a canary (PR 8.3).
- The generated ConfigMap carries `argocd.argoproj.io/sync-options: Prune=false`. During a canary the stable pods
  still reference the previous ConfigMap, so Argo CD must not delete it. Old ConfigMaps are a few hundred bytes
  each; clean them up occasionally.

### Who changes it
- `scripts/release_model.py release --version N` opens a PR from `release/model-release-vN-<timestamp>` that
  changes only that file, labelled `model-release`. It uses the GitHub REST API (no `git` binary), so it can run as
  an Airflow task after the gates pass (wired up in PR 8.6).
- When `MLFLOW_TRACKING_URI` is set, it refuses versions tagged `sentinel.bad_model` unless `--allow-bad-model` is
  given (used only for the Phase 8 rollback evidence runs).
- `release_model.py revert --to-version M | --to-alias` opens the matching revert PR after an aborted canary,
  so Git matches what the cluster actually serves again.

### Who merges it
`.github/workflows/model-release-automerge.yml` merges a PR only if **all** of these hold:
1. same-repository branch named `release/model-*` with the `model-release` label;
2. the PR changes exactly one file, `infra/k8s/overlays/dev/model-release.env`;
3. the file is exactly `SENTINEL_MODEL_VERSION=<positive integer or empty>`, one line;
4. the `CI` workflow run for the PR's head commit concluded `success`.
It reads everything through the GitHub API and never checks out or runs code from the PR. It merges with
`--match-head-commit`, so a push after the checks can't slip in.

### Credentials
- The release script needs a **fine-grained personal access token**: this repository only, permissions
  **Contents: read and write** and **Pull requests: read and write**, with a short expiry (≤ 90 days). The repo
  owner creates it; it is stored only as a SOPS-encrypted Kubernetes Secret for the Airflow task (ADR-0010).
  It is never committed, logged or passed on the command line.
- The auto-merge workflow uses the built-in `GITHUB_TOKEN` (job-scoped `contents: write`,
  `pull-requests: write`). PRs opened with the fine-grained token trigger CI normally; PRs opened with
  `GITHUB_TOKEN` would not, which is why the release script does not use it.

## Plain-English Explanation
Releasing a model is now "open a pull request that changes one number". A robot opens it, and a second robot
merges it, but only if the PR changes that one number and nothing else, and all the normal checks passed. After
the merge, Argo CD rolls it out like any other change, and Argo Rollouts decides whether the new model is healthy.
If the canary fails, the cluster rolls back on its own, and the script opens a revert PR so Git tells the truth
again. Every release and rollback is visible in the Git history.

## Consequences
### Positive
- GitOps holds: every model change is a reviewed-by-rules commit, and Argo CD never fights the automation.
- A full audit trail (PR, CI run, merge commit, rollout) for each release and revert.
- The guard workflow is small enough to explain line by line in an interview.

### Negative / Trade-offs
- A long-lived write token exists. It's limited to one repo and two permissions, stored encrypted, and expires.
  Rotate it by creating a new token and re-encrypting the Secret (`scripts/encrypt_secrets.py`).
- Release latency includes PR CI (manifest-only path, a few minutes) plus the Argo CD poll interval.
- Between an aborted canary and the merged revert PR, Git says version N while version N−1 serves. Argo Rollouts
  shows the Rollout as `Degraded` for that window; the runbook covers it.
- Generated ConfigMaps accumulate because pruning is off for them.
