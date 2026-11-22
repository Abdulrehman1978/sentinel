"""scripts/open_pr.py

Opens a Pull Request from feat/phase-5-continuous-retraining-gates to main.
"""

import json
import sys
import urllib.request
from pathlib import Path

TOKEN_PATH = Path.home() / ".sentinel" / "github_token.txt"
if not TOKEN_PATH.exists():
    print(f"ERROR: Missing token at {TOKEN_PATH}")
    sys.exit(1)

with open(TOKEN_PATH) as f:
    token = f.read().strip()

REPO = "Abdulrehman1978/sentinel"
HEADERS = {
    "Authorization": f"token {token}",
    "Accept": "application/vnd.github.v3+json",
    "User-Agent": "Sentinel-PR-Opener",
}

PR_TITLE = "feat(mlops): Phase 5 - KubernetesPodOperator Retraining, Pure Gates & MLflow Promotion"

PR_BODY = """## Phase 5: Automated Evaluation Gates & Continuous Retraining Governance

### Summary of Changes

1. **Pure Mathematical Evaluation Gates (`pipelines/evaluation/gates.py`)**:
   - **Gate 1: Statistical Non-Inferiority**: Paired bootstrap lower 95% CI >= -0.010.
   - **Gate 2: Operational Recall Floor**: Recall >= 0.80 at FPR <= 1.0%.
   - **Gate 3: Single-Request Latency SLO**: P95 latency <= 100 ms over 500 requests.
   - **Gate 4: Training Data Contract**: 100% pass on Great Expectations suite.
   - **Gate 5: Reproducibility Verification**: Max probability diff <= 10^-5 across runs.
   - **Gate 6: Slice Performance Equity**: PR-AUC >= 0.70 on slices with N_pos >= 30.
   - **Gate 7: Artifact Completeness**: Model signature, SHAP summary, git SHA, dataset hash.
   - **Gate 8: Model Format & Security**: Native booster serialization, SHA-256 validation.

2. **Great Expectations Suite (`pipelines/validation/suite.py`)**:
   - Validates schema, nullability, categories, amounts, and step bounds.

3. **Airflow Orchestrator Governance & Security**:
   - Deployed Apache Airflow 2.10.5 in `sentinel-mlops` under restricted Pod Security.
   - Added emptyDir volumes for `/opt/airflow/logs` and `/tmp`.
   - Rotated Airflow admin password with zero secret leakage in logs.
   - Airflow RBAC and NetworkPolicy for KubernetesPodOperator training isolation.

4. **Architecture Decision Records**:
   - **ADR-0004**: Orchestrator Selection & Memory Governance.
   - **ADR-0015**: Holdout Dataset Governance (step > 600, 103,573 rows).
   - **ADR-0016**: Airflow 2.x vs. 3.x Selection & CVE Mitigations.
   - **ADR-0017**: Evaluation Gating Thresholds & Business Cost Optimization.

5. **Test Coverage & Live Runs**:
   - Coverage >= 88% across pipelines and services (94 passed, 1 skipped).
   - Run 1 (rejected_inferior): Quarantined, champion preserved.
   - Run 2 (passing): 5.78M rows streamed from MinIO, promoted to challenger alias.
   - Run 3 (oom_test): Isolated training pod OOMKilled without harming Airflow scheduler.
"""


def main() -> None:
    # First check if PR already exists
    list_url = f"https://api.github.com/repos/{REPO}/pulls?head=Abdulrehman1978:feat/phase-5-continuous-retraining-gates&state=open"
    req = urllib.request.Request(list_url, headers=HEADERS)
    with urllib.request.urlopen(req) as resp:
        existing = json.load(resp)
        if existing:
            pr = existing[0]
            pr_num = pr["number"]
            print(f"PR already open: #{pr_num} - {pr['html_url']}")
            # Update title and body
            patch_url = f"https://api.github.com/repos/{REPO}/pulls/{pr_num}"
            payload = {"title": PR_TITLE, "body": PR_BODY}
            data = json.dumps(payload).encode("utf-8")
            patch_req = urllib.request.Request(
                patch_url, data=data, headers=HEADERS, method="PATCH"
            )
            with urllib.request.urlopen(patch_req) as patch_resp:
                patched = json.load(patch_resp)
                print(f"Updated PR #{pr_num}: {patched['title']}")
            return

    create_url = f"https://api.github.com/repos/{REPO}/pulls"
    payload = {
        "title": PR_TITLE,
        "head": "feat/phase-5-continuous-retraining-gates",
        "base": "main",
        "body": PR_BODY,
    }
    data = json.dumps(payload).encode("utf-8")
    post_req = urllib.request.Request(create_url, data=data, headers=HEADERS, method="POST")
    try:
        with urllib.request.urlopen(post_req) as resp:
            pr = json.load(resp)
            print(f"Successfully opened PR #{pr['number']}: {pr['html_url']}")
    except urllib.error.HTTPError as e:
        err_msg = e.read().decode("utf-8")
        print(f"HTTP Error {e.code}: {err_msg}")
        sys.exit(1)


if __name__ == "__main__":
    main()
