# Reactor Artifact Bus v1 Report

- Branch: `feature/reactor-artifact-bus-v1`
- Run ID: `reactor_artifact_bus_validation`
- Runtime: `agent-swarm-codex-runtime:local`

## Commands

- `PYTHONPATH=src python3 -m unittest discover -s tests -v`
- `scripts/run_reactor_artifact_bus_validation.sh`

## Summary

- `passed=true`
- `worker_count=3`
- `success_count=3`
- `failure_count=0`
- `final_gate.source.type=reactor_digest`
- `digest.validation.all_artifacts_present=true`
- `digest.validation.all_artifacts_schema_valid=true`

## Artifact Bus

- `.artifacts/reactor_artifact_bus_validation/workers/W01/agent_result.yaml`
- `.artifacts/reactor_artifact_bus_validation/workers/W01/verification.yaml`
- `.artifacts/reactor_artifact_bus_validation/workers/W01/metrics.yaml`
- `.artifacts/reactor_artifact_bus_validation/workers/W02/agent_result.yaml`
- `.artifacts/reactor_artifact_bus_validation/workers/W02/verification.yaml`
- `.artifacts/reactor_artifact_bus_validation/workers/W02/metrics.yaml`
- `.artifacts/reactor_artifact_bus_validation/workers/W03/agent_result.yaml`
- `.artifacts/reactor_artifact_bus_validation/workers/W03/verification.yaml`
- `.artifacts/reactor_artifact_bus_validation/workers/W03/metrics.yaml`
- `.artifacts/reactor_artifact_bus_validation/reactor/supervisor_digest.yaml`
- `.artifacts/reactor_artifact_bus_validation/supervisor/final_gate.yaml`

## Cleanup

- `git_status_clean=true`
- `orphan_worktrees=false`
- `temp_prompt_files=false`

## Failure Scenario Coverage

- `VERIFICATION_ARTIFACT_MISSING`: covered by `tests/test_reactor_digest.py`
- `METRICS_ARTIFACT_INVALID`: covered by `tests/test_reactor_digest.py`
- `REACTOR_DIGEST_MISSING`: covered by `tests/test_supervisor_digest_only_gate.py`
- `REACTOR_DIGEST_INVALID`: covered by `tests/test_supervisor_digest_only_gate.py`

## Evidence Paths

- `.artifacts/reactor_artifact_bus_validation/reactor/supervisor_digest.yaml`
- `.artifacts/reactor_artifact_bus_validation/supervisor/final_gate.yaml`
- `reports/runtime/reactor_artifact_bus_validation_matrix.yaml`
- `reports/runtime/reactor_artifact_bus_v1_report.md`
- `.swarm-runs/reactor_artifact_bus_validation/supervisor-result.json`
