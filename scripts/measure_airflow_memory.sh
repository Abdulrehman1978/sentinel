#!/usr/bin/env bash
set -euo pipefail

echo "=== Kubernetes Pods in sentinel-mlops ==="
kubectl get pods -n sentinel-mlops -o wide

AIRFLOW_POD=$(kubectl get pods -n sentinel-mlops -l app.kubernetes.io/name=airflow -o jsonpath='{.items[0].metadata.name}')

echo ""
echo "=== Airflow Pod Processes and Memory (RSS) ==="
kubectl exec -n sentinel-mlops "${AIRFLOW_POD}" -c airflow -- python3 -c '
import os, glob

header_pid = "PID"
header_rss = "RSS (MB)"
header_cmd = "COMMAND"
total_rss = 0
print(f"{header_pid:<8} {header_rss:<12} {header_cmd}")
print("-" * 60)
for pid_dir in sorted(glob.glob("/proc/[0-9]*"), key=lambda x: int(os.path.basename(x))):
    pid = os.path.basename(pid_dir)
    try:
        with open(f"{pid_dir}/cmdline", "rb") as f:
            cmd = f.read().replace(b"\x00", b" ").decode("utf-8", errors="replace").strip()
        with open(f"{pid_dir}/statm", "r") as f:
            rss_pages = int(f.read().split()[1])
            rss_mb = (rss_pages * 4096) / (1024 * 1024)
            total_rss += rss_mb
        if cmd:
            print(f"{pid:<8} {rss_mb:<12.1f} {cmd[:60]}")
    except (FileNotFoundError, PermissionError):
        continue

print("-" * 60)
print(f"Total Airflow Container RSS: {total_rss:.1f} MB ({total_rss / 1024:.2f} GB)")
'

echo ""
echo "=== Host Memory (free -h) ==="
free -h

echo ""
echo "=== Docker Container Resource Usage (docker stats --no-stream) ==="
docker stats --no-stream --format "table {{.Name}}\t{{.CPUPerc}}\t{{.MemUsage}}\t{{.MemPerc}}\t{{.NetIO}}\t{{.BlockIO}}"
