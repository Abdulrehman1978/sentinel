#!/usr/bin/env python3
import json
import subprocess

log_path = (
    "/opt/airflow/logs/dag_id=continuous_retraining_and_gating/"
    "run_id=manual__2026-11-22T12:49:21+00:00/task_id=retrain_and_evaluate_candidate/attempt=1.log"
)
cmd = ["kubectl", "exec", "-n", "sentinel-mlops", "deploy/airflow", "--", "cat", log_path]
res = subprocess.run(cmd, capture_output=True, text=True, check=True)
text = res.stdout

start_marker = "--- AUDIT MANIFEST JSON BEGIN (phase5_passing.json) ---"
end_marker = "--- AUDIT MANIFEST JSON END (phase5_passing.json) ---"

if start_marker in text and end_marker in text:
    raw = text.split(start_marker)[1].split(end_marker)[0]
    lines = [line.split("[base] ")[-1] for line in raw.strip().split("\n") if "[base] " in line]
    # find where { starts and } ends
    joined = "\n".join(lines)
    first_brace = joined.find("{")
    last_brace = joined.rfind("}")
    clean_json = joined[first_brace : last_brace + 1]
    parsed = json.loads(clean_json)
    with open("results/phase5_passing.json", "w") as f:
        json.dump(parsed, f, indent=2)
    print("✓ Successfully saved results/phase5_passing.json")
else:
    print("Markers not found in log")
