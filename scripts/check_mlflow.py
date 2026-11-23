"""scripts/check_mlflow.py

Audit helper script to query registered model versions and aliases in MLflow.
"""

import mlflow


def main() -> None:
    client = mlflow.tracking.MlflowClient("http://localhost:5000")
    m = client.get_registered_model("sentinel-fraud-model")
    print("Registered Model:", m.name)
    print("Aliases:", m.aliases)
    versions = client.search_model_versions("name='sentinel-fraud-model'")
    for v in versions:
        print(f"Version {v.version} (run {v.run_id}): aliases={v.aliases}, stage={v.current_stage}")


if __name__ == "__main__":
    main()
