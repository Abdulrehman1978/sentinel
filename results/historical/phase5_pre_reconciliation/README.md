# Phase 5 Pre-Reconciliation Results — Historical Archive

> **Status:** Superseded. These files are kept as evidence that the gate logic
> and OOM isolation worked correctly. They are **not** authoritative for
> provenance or PR-AUC numbers. See the files in `results/` for the
> corrected, re-run results.

## Why these files are archived

The result files committed in `4314f74` (Phase 5 closeout reconciliation) had
two provenance inconsistencies discovered during review:

1. **Image mismatch:** The passing and rejected-inferior runs recorded
   `training_container_image = ghcr.io/abdulrehman1978/sentinel-training:d547f86`
   but the actual training job executed with a locally-built image
   (`sentinel-training:latest`) before the CI-built GHCR image was available.
   The image field was edited post-hoc to look correct.

2. **Champion PR-AUC function drift:** Early Phase 3/4 runs computed PR-AUC
   with `sklearn.metrics.roc_auc_score` applied to precision/recall pairs
   (trapezoidal), giving 0.9903. Gate 1 was later standardised to
   `average_precision_score` (left-Riemann-sum, the canonical definition),
   giving 0.9882 for the same champion run `f6fc5495f9674b75ba79ccf02f2a438f`.
   The historical files mixed these two values across runs.

## What the re-run corrected

- All three scenarios re-run from `ghcr.io/abdulrehman1978/sentinel-training:d547f86`
  (CI-built image, SHA recorded from `kubectl describe pod`)
- Champion PR-AUC computed by `pipelines.evaluation.gating.calc_pr_auc`
  (`average_precision_score`) in every run = **0.9882** consistently
- Real `git_sha` from inside the container at training time
- Real image digest from `kubectl describe pod`

## Commit that produced these archived files

`4314f74` — `docs(audit): reconcile Phase 5 closeout audit artifacts`

## Files in this directory

| File | Scenario | Provenance issue |
|---|---|---|
| `phase5_passing.json` | Candidate passes all 8 gates, promoted to challenger v2 | Image field edited post-hoc |
| `phase5_rejected_inferior.json` | Candidate with injected jitter fails gates 1/2/5/6 | Image field edited post-hoc |
| `phase5_oom_test.json` | Synthetic allocator pod OOMKilled at 256Mi | Used docker-imported image, not GHCR |
| `phase5_oom_describe.txt` | `kubectl describe pod` output for OOM pod | Accurate — no provenance issue |

## What was valid in these files

- Gate logic (which gates pass/fail and why) is correct
- Gate 5 injection is correctly declared (`injected_negative_control: true`)
- Latency measurements are real (1.05 ms P95 — in-pod booster inference)
- OOM isolation is real (exit_code 137, airflow_scheduler_restarts: 0)
- Holdout hash is correct (`7c635c7…`)
- Candidate checksums are unique per run
