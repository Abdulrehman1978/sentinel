"""scripts/benchmark_concurrent_tasks.py

Measures Airflow container cgroup memory during concurrent LocalExecutor task execution.
"""

import subprocess
import time

POD_NS = "sentinel-mlops"


def get_airflow_pod() -> str:
    res = subprocess.run(
        [
            "kubectl",
            "get",
            "pods",
            "-n",
            POD_NS,
            "-l",
            "app.kubernetes.io/name=airflow",
            "-o",
            "jsonpath={.items[0].metadata.name}",
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    return res.stdout.strip()


def main() -> None:
    pod = get_airflow_pod()
    print(f"Airflow pod: {pod}")

    print("1. Unpausing and triggering DAG test_concurrent_tasks...")
    subprocess.run(
        [
            "kubectl",
            "exec",
            "-n",
            POD_NS,
            pod,
            "--",
            "airflow",
            "dags",
            "unpause",
            "test_concurrent_tasks",
        ],
        check=True,
    )
    subprocess.run(
        [
            "kubectl",
            "exec",
            "-n",
            POD_NS,
            pod,
            "--",
            "airflow",
            "dags",
            "trigger",
            "test_concurrent_tasks",
        ],
        check=True,
    )

    print("2. Monitoring cgroup memory during concurrent task execution (30s)...")
    samples: list[float] = []
    start = time.time()
    while time.time() - start < 30:
        out = subprocess.run(
            ["kubectl", "exec", "-n", POD_NS, pod, "--", "cat", "/sys/fs/cgroup/memory.current"],
            capture_output=True,
            text=True,
        )
        if out.returncode == 0 and out.stdout.strip().isdigit():
            val = int(out.stdout.strip())
            val_mb = val / (1024 * 1024)
            samples.append(val_mb)
            print(f"t={time.time() - start:4.1f}s: {val_mb:.1f} MiB")
        time.sleep(1.0)

    if samples:
        print("-" * 50)
        print(f"Baseline idle: {samples[0]:.1f} MiB")
        print(f"Peak memory:   {max(samples):.1f} MiB ({max(samples) / 1024:.2f} GiB)")
        print(f"Delta:         +{max(samples) - samples[0]:.1f} MiB")


if __name__ == "__main__":
    main()
