# ADR 0025: Pin the Serving Model Version in the Pod Template (Enables Canary Releases)

## Status
Accepted (Phase 8 plan approved 2026-12-07)

## Context
The inference API loads its model by MLflow alias (`models:/sentinel-fraud-model@champion`) at start-up. Promoting
a model means moving the `champion` alias and restarting or hot-reloading pods. That has three problems for
Phase 8 (progressive delivery, AGENTS.md §10.3):

1. **No canary is possible.** Argo Rollouts starts a canary only when the pod template changes. Moving an alias
   changes nothing in Kubernetes, so there is no new ReplicaSet to send 5% of traffic to.
2. **No safe rollback.** Once the alias moves, every pod that restarts or reloads picks up the new model. A
   rollback means moving the alias back by hand, and any pod that reloaded in between was serving the bad model.
3. **Git doesn't record what is serving.** GitOps (ADR-0013) says the cluster state is in Git, but the model
   actually serving depends on a registry pointer that Git never sees.

## Options Considered
1. **Keep alias-only serving.** Simplest, but rules out Argo Rollouts canaries and automatic rollback.
2. **Bake the model into the image.** The image tag changes per model, so canaries work. But each retrain triggers
   a ~1.6 GB image build and push, which is too slow and heavy for this laptop and CI.
3. **Pin the registry version in the pod template (chosen).** A new optional setting,
   `SENTINEL_MODEL_VERSION`, makes the API load `models:/sentinel-fraud-model/<version>`. Releasing a model is a
   one-line change to that env var in Git.

## Decision
- `SENTINEL_MODEL_VERSION` (positive integer; empty or unset means "not pinned"). When set, it **takes precedence
  over** `SENTINEL_MODEL_ALIAS` for both start-up loading and `/v1/model/reload`.
- A pin to a version that does not exist **fails closed** (start-up retries, then fails readiness). It never falls
  back to the alias, so a typo can't silently serve a different model.
- `/v1/model` reports `pinned_version` (null in alias mode). The `sentinel_model_load_status` metric label is
  `version-<N>` when pinned and the alias name otherwise.
- Alias mode is unchanged, so Docker Compose, tests and existing environments behave as before.
- In the cluster (Phase 8 PR 8.3), the Rollout's pod template sets `SENTINEL_MODEL_VERSION`. The release flow:
  1. Gates pass → the version gets the `challenger` alias (shadow scoring, as today).
  2. The release script commits `SENTINEL_MODEL_VERSION=<N>` to the dev overlay (Phase 8 PR 8.4).
  3. Argo CD syncs → Argo Rollouts starts the canary (5% → 25% → 50% → 100%) with Prometheus analysis.
  4. On success, `champion` moves to `<N>` so the registry matches what is serving. On abort, the stable
     ReplicaSet (old version) never stopped serving, and the release script opens a revert PR so Git matches the
     cluster again.

## Plain-English Explanation
Before, pods asked MLflow "which model is the champion?" every time they started, so changing the answer changed
every pod at once, with no way to test the new model on a small slice of traffic first. Now the exact model
version is written into the pod's configuration in Git. A new model means new pods, and Argo Rollouts can give
those new pods 5% of traffic, check their error rate, latency and scores, and either continue or throw them away.
The old pods keep serving the old model the whole time, which is what makes rollback instant and safe.

## Consequences
### Positive
- Real canaries and automatic rollback with no image rebuild per model.
- Git records exactly which model version serves traffic; Argo CD shows model releases as normal syncs.
- Fail-closed pins prevent serving the wrong model after a typo.

### Negative / Trade-offs
- Two sources of truth to keep aligned: the pinned version in Git and the `champion` alias in MLflow. The release
  script moves the alias only after a successful rollout; `docs/runbooks` will cover fixing a mismatch.
- Hot-reload (`/v1/model/reload`) no longer follows the alias while pinned, by design. Changing models in the
  cluster always goes through a rollout.
- The release step needs write access to Git (a fine-grained token, SOPS-encrypted; decided in the PR 8.4 ADR).
