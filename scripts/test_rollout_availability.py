#!/usr/bin/env python3
"""scripts/test_rollout_availability.py

Demonstrates zero-downtime rolling updates on Sentinel Inference API:
1. Spawns worker threads firing continuous /v1/predict requests.
2. Triggers `kubectl rollout restart deployment/inference-api -n sentinel-serving`.
3. Monitors `kubectl rollout status` until the new replica is completely ready and old replica terminated.
4. Aggregates metrics: total requests, successes, failures, error rate, p50/p95/p99 latency.
"""

import concurrent.futures
import json
import subprocess
import time
import urllib.error
import urllib.request
from typing import List

URL = "http://localhost:8000/v1/predict"
PAYLOAD = json.dumps({
    "step": 1,
    "type": "PAYMENT",
    "amount": 15.5,
    "nameOrig": "C11111",
    "oldbalanceOrg": 500.0,
    "nameDest": "M22222",
    "oldbalanceDest": 0.0,
}).encode("utf-8")

HEADERS = {"Content-Type": "application/json"}


def send_request() -> tuple[bool, float, int]:
    start = time.perf_counter()
    req = urllib.request.Request(URL, data=PAYLOAD, headers=HEADERS, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=3.0) as resp:
            elapsed_ms = (time.perf_counter() - start) * 1000.0
            return (resp.status == 200, elapsed_ms, resp.status)
    except urllib.error.HTTPError as e:
        elapsed_ms = (time.perf_counter() - start) * 1000.0
        return (False, elapsed_ms, e.code)
    except Exception:
        elapsed_ms = (time.perf_counter() - start) * 1000.0
        return (False, elapsed_ms, 0)


def main():
    print("=" * 70)
    print("Sentinel Zero-Downtime Rollout Availability Benchmark")
    print("=" * 70)
    print(f"Target: {URL}")
    print("Triggering rolling update on deployment/inference-api in sentinel-serving...")

    # Warmup request
    ok, ms, code = send_request()
    assert ok, f"Warmup request failed with code {code}"
    print(f"Warmup ping successful ({ms:.2f} ms). Starting request stream...")

    results: List[tuple[bool, float, int]] = []
    stop_flag = False

    def traffic_worker():
        while not stop_flag:
            res = send_request()
            results.append(res)
            time.sleep(0.02)  # ~50 requests per second across 2 workers

    executor = concurrent.futures.ThreadPoolExecutor(max_workers=2)
    futures = [executor.submit(traffic_worker) for _ in range(2)]

    time.sleep(1.0)
    print("\n[ROLLOUT] Executing: kubectl rollout restart deployment/inference-api -n sentinel-serving")
    restart_start = time.perf_counter()
    subprocess.run(
        ["wsl", "bash", "-lc", "kubectl rollout restart deployment/inference-api -n sentinel-serving"],
        check=True,
    )

    print("[ROLLOUT] Waiting for rollout to complete (kubectl rollout status)...")
    status_proc = subprocess.run(
        ["wsl", "bash", "-lc", "kubectl rollout status deployment/inference-api -n sentinel-serving --timeout=60s"],
        capture_output=True,
        text=True,
    )
    restart_duration = time.perf_counter() - restart_start
    print(status_proc.stdout.strip())

    # Let traffic run for 2 more seconds
    time.sleep(2.0)
    stop_flag = True
    for f in futures:
        f.result()
    executor.shutdown()

    # Calculate statistics
    total = len(results)
    successes = sum(1 for ok, _, _ in results if ok)
    failures = total - successes
    latencies = sorted([ms for ok, ms, _ in results if ok])

    p50 = latencies[int(len(latencies) * 0.50)] if latencies else 0.0
    p95 = latencies[int(len(latencies) * 0.95)] if latencies else 0.0
    p99 = latencies[int(len(latencies) * 0.99)] if latencies else 0.0

    print("\n" + "=" * 70)
    print("BENCHMARK RESULTS")
    print("=" * 70)
    print(f"Total Requests:       {total}")
    print(f"Successful (HTTP 200): {successes}")
    print(f"Failed Requests:      {failures}")
    print(f"Failure Rate:         {failures / total * 100:.2f}%")
    print(f"Rollout Duration:     {restart_duration:.2f} s")
    if latencies:
        print(f"Latency P50:          {p50:.2f} ms")
        print(f"Latency P95:          {p95:.2f} ms")
        print(f"Latency P99:          {p99:.2f} ms")
    print("=" * 70)

    if failures > 0:
        print(f"WARNING: Detected {failures} dropped requests during rollout!")
    else:
        print("SUCCESS: ZERO failures detected during full Kubernetes rolling update!")


if __name__ == "__main__":
    main()
