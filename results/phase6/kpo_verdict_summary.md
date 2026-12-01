# Phase 6 KPO Retraining Verification Summary

- **Pod:** `retrain-candidate-pod-ekehm9ff` (`sentinel-mlops`, status `Completed`)
- **Image:** `ghcr.io/abdulrehman1978/sentinel-training:1fc708d`
- **Secret Injection:** Received `AWS_ACCESS_KEY_ID` and `AWS_SECRET_ACCESS_KEY` from `s3-credentials` and successfully read `s3://sentinel-dvc/data/paysim.csv` from MinIO.
- **MLflow Run:** `0d4c25fe86f9480880f960a919925827` (`retrain_candidate_passing`)
- **Gate Verdict:** **FAILED overall** (6/8 gates passed; Gates 7 & 8 failed because `GIT_COMMIT_SHA` defaulted to `"unknown"` in the manual DAG run, triggering `valid_git_sha (placeholder rejected)`).
  - Gates 1–6 (Statistical Non-Inferiority, Operational Recall at Fixed FPR, Single-Request Latency SLO, Data Validation Contract, Reproducibility Verification, Slice Performance Equity): **PASSED**
  - Gate 7 (Artifact Completeness): **FAILED** (`valid_git_sha`)
  - Gate 8 (Model Format & Security): **FAILED** (`git_unknown_sha`)
- **Registry Impact:**
  - `challenger` alias: **NOT SET** (blocked by Gate 7/8 failure)
  - `champion` alias (`sentinel-fraud-model` v1, Run ID `b6b9e0a4dbc24a81aeab9c360b27b11f`): **UNTOUCHED**
