# Runbook: Model Release and Revert (ADR-0025, ADR-0027)

## What a release is
`infra/k8s/overlays/dev/model-release.env` holds one line, `SENTINEL_MODEL_VERSION=<N>` (empty = serve by the
`champion` alias). Changing it changes the inference pods' template, and Argo Rollouts canaries the new version.
Only `scripts/release_model.py` should edit this file, through a PR.

## One-time setup: release token
1. GitHub → Settings → Developer settings → Fine-grained tokens → Generate new token.
2. Repository access: **only** `Abdulrehman1978/sentinel`. Permissions: **Contents: Read and write**,
   **Pull requests: Read and write**. Expiry: 90 days or less.
3. Keep it out of shell history: `read -rs GITHUB_TOKEN && export GITHUB_TOKEN`.
4. For the in-cluster Airflow task (PR 8.6), store it as a SOPS-encrypted Secret like the other secrets
   (`scripts/encrypt_secrets.py`). Never commit it in plain text.

## Release a version
```bash
# preview: reads Git only, writes nothing
uv run python scripts/release_model.py --dry-run release --version 7
# open the PR (checks MLflow first if MLFLOW_TRACKING_URI is set)
uv run python scripts/release_model.py release --version 7 --reason "gates passed: run abc123"
```
The `Model Release Auto-merge` workflow merges it once CI passes. Then Argo CD syncs and the canary starts:
```bash
kubectl argo rollouts get rollout inference-api -n sentinel-serving --watch   # after PR 8.3
```

## After an aborted canary
The cluster has already rolled back to the stable version. Put Git back in line:
```bash
uv run python scripts/release_model.py revert --to-version 6     # or: revert --to-alias
```
Until the revert PR merges, Git says version N but the cluster serves N−1, and the Rollout shows `Degraded`.
That's expected.

## If the auto-merge workflow refuses a PR
Open the workflow run. Each guard prints why it failed:
- *only the release file changed*: the PR touched other files, so it isn't a release PR. Close it.
- *release file content*: the file isn't a single `SENTINEL_MODEL_VERSION=<N>` line. Close it and rerun the script.
- *CI did not succeed*: fix the cause (usually manifest validation), then rerun the script.

## Registry and Git disagree
`champion` in MLflow should point at the version pinned in Git once a rollout completes. Check both:
```bash
cat infra/k8s/overlays/dev/model-release.env
uv run python scripts/check_mlflow_aliases.py
```
If they differ after a successful rollout, move the alias to the pinned version. Git is the source of truth for
what serves.
