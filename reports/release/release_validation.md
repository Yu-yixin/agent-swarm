# Release Validation

## Result

The repository passes the mandatory v1 release-preparation validation slice that can be run without regenerating tracked evidence files.

## Environment

- date: `2026-05-18`
- branch: `feat/planner-driven-cognition-fill-v1`
- commit: `10c22180e8eb2df1210b4abf4c059a8c43fde372`
- python: `3.12.3`
- git: `2.43.0`
- docker: `29.4.2`

## Commands Run

### Governance validator

```bash
bash agent-swarm-cognition/scripts/validate_unresolved_node_governance.sh
```

Result: `PASS`

### Cognition planner and fill regression slice

```bash
PYTHONPATH=src python3 -m unittest \
  tests.test_cognition_planner_pipeline \
  tests.test_cognition_fill_loop \
  tests.test_cognition_batch_runner \
  tests.test_graph_regression_and_replanning -v
```

Result: `PASS` (`14` tests)

### Full unit test suite

```bash
PYTHONPATH=src python3 -m unittest discover -s tests -v
```

Result: `PASS` (`186` tests)

### CLI smoke: dry-run planner

```bash
tmpdir="$(mktemp -d)"
PYTHONPATH=src python3 -m swarm_orchestrator run \
  --request requests/product_request.example.yaml \
  --dry-run-planner \
  --run-id release-smoke \
  --output-root "$tmpdir"
```

Result: `PASS`

Artifacts produced in a temporary directory:

- `planner_plan.yaml`
- `planner_score.yaml`
- `review_required.yaml`

### CLI smoke: task-split planner

```bash
PYTHONPATH=src python3 -m swarm_orchestrator task-split-plan \
  --input tests/fixtures/task_splitting/runtime_task_splitting_demo.yaml
```

Result: `PASS`

## Not Run As Mandatory Release Checks

- tracked-evidence regeneration scripts under `scripts/` that rewrite `reports/cognition/`
- advanced Docker/Codex validation scripts that rewrite `.swarm-runs/`, `.artifacts/`, or tracked runtime reports

## Validation Conclusion

- clean clone bootable: `YES`, for the documented dry-run and task-split paths
- all core tests pass: `YES`
- governance validation passes: `YES`
- quickstart runnable: `YES`, using `PYTHONPATH=src` or an editable install

