# Phase 8 Rollout Evidence

Save each live run as raw JSON in this directory, with Grafana screenshots alongside it. Do not invent or edit measurements. Each run must identify its candidate version, expected outcome, start time, current Git SHA, host details, and exact release command.

## Run a good candidate

Start the evidence watcher before the release PR is opened:

```bash
uv run python scripts/rollout_evidence.py \
  --started-at "<UTC timestamp with timezone>" \
  --candidate-version 7 \
  --expect promoted \
  --output results/rollouts/good-v7.json
```

In a second terminal, release the already registered and quality-gated model:

```bash
uv run python scripts/release_model.py release --version 7 --reason "Phase 8 good-model run"
```

The watcher finishes only when the candidate version is configured and the Rollout reports the current generation Healthy.

## Run deliberate bad candidates

Build a fixture from the known-good champion using [scripts/build_bad_models.py](../../scripts/build_bad_models.py):

```bash
uv run python scripts/build_bad_models.py --kind shuffled
uv run python scripts/build_bad_models.py --kind slow --slow-ms 300
```

The builder tags the registered versions, so the release helper refuses them unless explicitly allowed for an evidence run. Start the watcher with `--expect rolled-back` and `--candidate-version <bad-version>`, then open the release PR with `--allow-bad-model`:

```bash
uv run python scripts/release_model.py release --version 8 --reason "Phase 8 shuffled-feature rollback evidence" --allow-bad-model
```

The rollback duration is calculated from the failed AnalysisRun completion timestamp to the first observed Traefik route with stable weight 100 and canary weight 0. The route timestamp is observed by polling, so the recorded interval has the configured poll cadence as its timing bound. Preserve the raw events and analysis results in the JSON.

## Screenshots and current status

For each run, save a Grafana screenshot showing the Delivery dashboard's rollout, analysis, error, latency, and model-score panels. Current status: **no live Phase 8 runs or screenshots recorded**. Static tests and manifest validation do not satisfy cluster acceptance.
