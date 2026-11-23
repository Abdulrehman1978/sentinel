"""scripts/check_ci.py

Queries GitHub Actions workflow runs and jobs using token in ~/.sentinel/github_token.txt.
"""

import json
import urllib.request
from pathlib import Path

TOKEN_PATH = Path.home() / ".sentinel" / "github_token.txt"
if not TOKEN_PATH.exists():
    wsl_cand = Path(r"\\wsl.localhost\Ubuntu-24.04\home\abdulrehman\.sentinel\github_token.txt")
    if wsl_cand.exists():
        TOKEN_PATH = wsl_cand

with open(TOKEN_PATH) as f:
    token = f.read().strip()

REPO = "Abdulrehman1978/sentinel"
HEADERS = {
    "Authorization": f"token {token}",
    "Accept": "application/vnd.github.v3+json",
    "User-Agent": "Sentinel-CI-Checker",
}


def check_runs() -> None:
    url = f"https://api.github.com/repos/{REPO}/actions/runs?per_page=2"
    req = urllib.request.Request(url, headers=HEADERS)
    with urllib.request.urlopen(req) as resp:
        data = json.load(resp)
        for r in data.get("workflow_runs", []):
            print(f"=== Run {r['id']} ({r['event']}) ===")
            print(f"Status: {r['status']}, Conclusion: {r['conclusion']}, SHA: {r['head_sha'][:7]}")
            jobs_url = r["jobs_url"]
            jreq = urllib.request.Request(jobs_url, headers=HEADERS)
            try:
                with urllib.request.urlopen(jreq) as jresp:
                    jdata = json.load(jresp)
                    for j in jdata.get("jobs", []):
                        print(f"  - {j['name']}: {j['status']} ({j['conclusion']})")
                        if j["status"] == "in_progress" or j["conclusion"] == "failure":
                            for s in j.get("steps", []):
                                if s["status"] != "completed" or s["conclusion"] != "success":
                                    step_msg = f"{s['status']} ({s['conclusion']})"
                                    print(f"      step: {s['name']} -> {step_msg}")
            except Exception as e:
                print(f"  Error fetching jobs: {e}")


if __name__ == "__main__":
    check_runs()
