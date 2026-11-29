# mypy: disable-error-code="attr-defined"
"""Great Expectations validation suite for PaySim fraud transaction datasets."""

from typing import Any

import great_expectations as gx
import pandas as pd

REQUIRED_COLUMNS = [
    "step",
    "type",
    "amount",
    "nameOrig",
    "oldbalanceOrg",
    "nameDest",
    "oldbalanceDest",
    "isFraud",
]

ALLOWED_TYPES = ["CASH_IN", "CASH_OUT", "DEBIT", "PAYMENT", "TRANSFER"]


def build_expectation_suite(
    context: Any,
    suite_name: str = "paysim_contract_suite",
    min_step: int = 1,
    max_step: int | None = 743,
) -> Any:
    """Build and register the Great Expectations suite for raw financial transactions.

    Supports configurable simulation step boundaries to accommodate expanding transaction windows.
    """
    try:
        suite = context.suites.get(suite_name)
    except Exception:
        suite = context.suites.add(gx.ExpectationSuite(name=suite_name))

    # 1. Schema expectation
    suite.add_expectation(
        gx.expectations.ExpectTableColumnsToMatchSet(
            column_set=REQUIRED_COLUMNS,
            exact_match=False,
        )
    )

    # 2. Non-null expectations on all required columns
    for col in REQUIRED_COLUMNS:
        suite.add_expectation(gx.expectations.ExpectColumnValuesToNotBeNull(column=col))

    # 3. Categorical values expectation
    suite.add_expectation(
        gx.expectations.ExpectColumnValuesToBeInSet(
            column="type",
            value_set=ALLOWED_TYPES,
        )
    )

    # 4. Numeric value bounds
    suite.add_expectation(
        gx.expectations.ExpectColumnValuesToBeBetween(
            column="amount",
            min_value=0.0,
        )
    )
    step_kwargs: dict[str, Any] = {"column": "step", "min_value": min_step}
    if max_step is not None:
        step_kwargs["max_value"] = max_step
    suite.add_expectation(gx.expectations.ExpectColumnValuesToBeBetween(**step_kwargs))
    suite.add_expectation(
        gx.expectations.ExpectColumnValuesToBeBetween(
            column="oldbalanceOrg",
            min_value=0.0,
        )
    )
    suite.add_expectation(
        gx.expectations.ExpectColumnValuesToBeBetween(
            column="oldbalanceDest",
            min_value=0.0,
        )
    )

    # 5. Target label validity
    suite.add_expectation(
        gx.expectations.ExpectColumnValuesToBeInSet(
            column="isFraud",
            value_set=[0, 1],
        )
    )

    return suite


def run_data_validation(
    df: pd.DataFrame,
    min_step: int = 1,
    max_step: int | None = 743,
) -> dict[str, Any]:
    """Execute Great Expectations suite on input dataframe and return structured results."""
    # Fast schema pre-check to prevent GX crash on missing columns
    missing_cols = [c for c in REQUIRED_COLUMNS if c not in df.columns]
    if missing_cols:
        return {
            "success": False,
            "error": f"Missing required columns: {missing_cols}",
            "passed_expectations": 0,
            "total_expectations": len(REQUIRED_COLUMNS) + 6,
            "success_percent": 0.0,
            "failed_columns": missing_cols,
        }

    context = gx.get_context(mode="ephemeral")
    suite_suffix = f"{min_step}_{max_step if max_step is not None else 'inf'}"
    suite = build_expectation_suite(
        context,
        suite_name=f"paysim_contract_suite_{suite_suffix}",
        min_step=min_step,
        max_step=max_step,
    )

    ds_name = "ephemeral_pandas_datasource"
    try:
        ds = context.data_sources.get(ds_name)
    except Exception:
        ds = context.data_sources.add_pandas(ds_name)

    asset_name = f"paysim_asset_{abs(hash(str(df.shape)))}"
    try:
        asset = ds.get_asset(asset_name)
    except Exception:
        asset = ds.add_dataframe_asset(asset_name)

    batch_def_name = "whole_dataframe_batch"
    try:
        batch_def = asset.get_batch_definition(batch_def_name)
    except Exception:
        batch_def = asset.add_batch_definition_whole_dataframe(batch_def_name)

    val_def_name = f"paysim_validation_{asset_name}"
    try:
        val_def = context.validation_definitions.get(val_def_name)
    except Exception:
        val_def = context.validation_definitions.add(
            gx.ValidationDefinition(name=val_def_name, data=batch_def, suite=suite)
        )

    res = val_def.run(batch_parameters={"dataframe": df})

    results_list = getattr(res, "results", [])
    passed = sum(1 for r in results_list if getattr(r, "success", False))
    total = len(results_list)
    success_percent = (passed / total * 100.0) if total > 0 else 0.0

    failed_expectations = []
    for r in results_list:
        if not getattr(r, "success", False):
            exp_config = getattr(r, "expectation_config", {})
            exp_type = getattr(exp_config, "type", "UnknownExpectation")
            kwargs = getattr(exp_config, "kwargs", {})
            failed_expectations.append(f"{exp_type}: {kwargs}")

    return {
        "success": bool(res.success),
        "passed_expectations": passed,
        "total_expectations": total,
        "success_percent": round(success_percent, 2),
        "failed_expectations": failed_expectations,
    }


def main() -> None:
    import argparse
    import os
    import sys
    from pathlib import Path

    parser = argparse.ArgumentParser(description="Sentinel Data Validation Contract Runner")
    parser.add_argument("--data-path", default="data/raw/paysim.csv", help="Path or S3 URI to data")
    parser.add_argument("--min-step", type=int, default=1, help="Minimum simulation step")
    parser.add_argument("--max-step", type=int, default=743, help="Maximum simulation step")
    parser.add_argument("--sample-rows", type=int, default=10000, help="Row count to validate")
    args = parser.parse_args()

    print("\n=======================================================")
    print("SENTINEL DATA INGESTION VALIDATION CONTRACT")
    print(f"Data Source: {args.data_path}")
    print("=======================================================\n")

    if args.data_path.startswith("s3://"):
        import s3fs

        s3_endpoint = os.getenv(
            "MLFLOW_S3_ENDPOINT_URL", "http://minio.sentinel-data.svc.cluster.local:9000"
        )
        s3_key = os.getenv("AWS_ACCESS_KEY_ID")
        s3_secret = os.getenv("AWS_SECRET_ACCESS_KEY")
        if not s3_key or not s3_secret:
            raise ValueError(
                "AWS_ACCESS_KEY_ID and AWS_SECRET_ACCESS_KEY must be set in the environment"
            )
        fs = s3fs.S3FileSystem(
            key=s3_key,
            secret=s3_secret,
            client_kwargs={"endpoint_url": s3_endpoint},
        )
        s3_path = args.data_path.replace("s3://", "")
        with fs.open(s3_path, "rb") as f:
            df = pd.read_csv(f, nrows=args.sample_rows)
    else:
        p = Path(args.data_path)
        if not p.exists():
            print(f"ERROR: Dataset not found at {p}")
            sys.exit(1)
        df = pd.read_csv(p, nrows=args.sample_rows)

    print(f"Validating {len(df):,} sample records against Great Expectations contract...")
    result = run_data_validation(df, min_step=args.min_step, max_step=args.max_step)

    print(f"Result: success={result['success']} ({result['success_percent']}%)")
    if not result["success"]:
        print(f"CONTRACT VIOLATIONS: {result['failed_expectations']}")
        print("FAIL CLOSED: Quarantining dataset. Alerting on-call.")
        sys.exit(1)

    print("Data contract passed. Dataset approved for ingestion/training.")


if __name__ == "__main__":
    main()
