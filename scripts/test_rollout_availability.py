#!/usr/bin/env python3
"""scripts/test_rollout_availability.py

Smoke test verifying zero-downtime rolling update availability on Sentinel Inference API:
1. Fires steady, rate-limited HTTP requests (10 req/s) at http://127.0.0.1:8000/v1/predict.
   (Note: explicitly uses 127.0.0.1 IPv4 to bypass Windows WSL2 ::1 IPv6 dual-stack timeout).
2. Executes `kubectl rollout restart deployment/inference-api -n sentinel-serving`.
3. Monitors `kubectl rollout status` until new pods are Ready and old pods drained.
4. Aggregates results: total requests, successes, failures, error rate, p50/p95/p99 latency.
5. Strictly labeled as a functional rollout smoke test (full k6 benchmark in Phase 9).
"""

import json
import subprocess
import sys
import time
import urllib.error
import urllib.request

URL = "http://127.0.0.1:8000/v1/predict"
PAYLOAD = json.dumps(
    {
        "step": 1,
        "type": "PAYMENT",
        "amount": 15.5,
        "nameOrig": "C11111",
        "oldbalanceOrg": 500.0,
        "nameDest": "M22222",
        "oldbalanceDest": 0.0,
    }
).encode("utf-8")

HEADERS = {"Content-Type": "application/json"}


def run_cmd(cmd: list[str]) -> subprocess.CompletedProcess[str]:
    """Runs a command via native shell or WSL depending on environment."""
    if sys.platform == "win32":
        return subprocess.run(["wsl", "-e"] + cmd, capture_output=True, text=True, check=True)
    return subprocess.run(cmd, capture_output=True, text=True, check=True)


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


def main() -> None:
    print("=" * 70)
    print("Sentinel Zero-Downtime Rollout Smoke Test (10 req/s)")
    print("NOTE: Strictly a functional availability smoke test, not a k6 load benchmark.")
    print("=" * 70)
    print(f"Target: {URL}")

    # Warmup ping
    ok, ms, code = send_request()
    if not ok:
        print(f"ERROR: Warmup request failed with HTTP code {code}")
        sys.exit(1)
    print(f"Warmup ping successful ({ms:.2f} ms). Starting 10 req/s stream...")

    results: list[tuple[bool, float, int]] = []
    stop_flag = False

    import threading

    def traffic_worker() -> None:
        # Rate-limited loop targeting exactly 10 requests per second (1 request every 100ms)
        interval = 0.100  # 100 ms
        while not stop_flag:
            loop_start = time.perf_counter()
            res = send_request()
            results.append(res)
            elapsed = time.perf_counter() - loop_start
            sleep_time = interval - elapsed
            if sleep_time > 0:
                time.sleep(sleep_time)

    worker = threading.Thread(target=traffic_worker, daemon=True)
    worker.start()

    # Allow traffic to stabilize for 2 seconds
    time.sleep(2.0)

    print(
        "\n[ROLLOUT] Triggering rolling restart of deployment/inference-api in sentinel-serving..."
    )
    restart_start = time.perf_counter()
    run_cmd(["kubectl", "rollout", "restart", "deployment/inference-api", "-n", "sentinel-serving"])

    print("[ROLLOUT] Monitoring rollout completion via kubectl rollout status...")
    try:
        proc = run_cmd(
            [
                "kubectl",
                "rollout",
                "status",
                "deployment/inference-api",
                "-n",
                "sentinel-serving",
                "--timeout=60s",
            ]
        )
        print(proc.stdout.strip())
    except subprocess.CalledProcessError as e:
        print(f"ERROR during rollout status: {e.stderr}")

    restart_duration = time.perf_counter() - restart_start

    # Cool-down traffic for 2 seconds
    time.sleep(2.0)
    stop_flag = True
    worker.join(timeout=2.0)

    # Calculate statistics
    total = len(results)
    successes = sum(1 for ok, _, _ in results if ok)
    failures = total - successes
    failure_codes: dict[int, int] = {}
    for ok, _ms, code in results:
        if not ok:
            failure_codes[code] = failure_codes.get(code, 0) + 1
    latencies = sorted([ms for ok, ms, _ in results if ok])

    p50 = latencies[int(len(latencies) * 0.50)] if latencies else 0.0
    p95 = latencies[int(len(latencies) * 0.95)] if latencies else 0.0
    p99 = latencies[int(len(latencies) * 0.99)] if latencies else 0.0

    print("\n" + "=" * 70)
    print("ROLLOUT SMOKE TEST RESULTS")
    print("=" * 70)
    print(f"Total Requests Sent:    {total}")
    print(f"Successful (HTTP 200):  {successes}")
    print(f"Failed Requests:        {failures}")
    print(f"Failure Rate:           {failures / total * 100:.2f}%")
    if failure_codes:
        print(f"Failure Breakdown:      {failure_codes}")
    print(f"Rollout Duration:       {restart_duration:.2f} s")
    if latencies:
        print(f"Observed Latency P50:   {p50:.2f} ms")
        print(f"Observed Latency P95:   {p95:.2f} ms")
        print(f"Observed Latency P99:   {p99:.2f} ms")
    print("=" * 70)

    if failures > 0:
        print(f"FAIL: Detected {failures} dropped requests during rolling update!")
        sys.exit(1)
    else:
        print("PASS: 100% availability (0 dropped requests) maintained during rolling update.")


if __name__ == "__main__":
    main()
