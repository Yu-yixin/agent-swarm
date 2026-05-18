# Failure Recovery v1 Report

- Branch: `chore/parallel-execution-self-review-and-merge`
- Validation scope: `failure-state correctness`
- Runtime freeze: `dependency_dag_v1`, `reactor_artifact_bus_v1`, `multi_worker_orchestration_v1`, `final_gate_v1`

## Commands

- `PYTHONPATH=src python3 -m unittest discover -s tests -v`
- `scripts/run_failure_recovery_validation.sh`
- `scripts/run_real_worker_validation.sh`

## Scenario Matrix

- `clean_replay_after_failure`: `pass`
- `interrupted_run_resume`: `pass`
- `invalidated_artifact_rejection`: `pass`
- `single_worker_failure`: `pass`
- `trusted_partial_replay`: `pass`
- `upstream_failure_blocking`: `pass`
- `real_docker_validation`: `pass`

## Replay Evidence

- `reusable_workers=['W01', 'W03']`
- `rerun_workers=['W02', 'W04']`
- `blocked_workers=['W04']`
- `launch_log=['W02', 'W04']`

## Required Outputs

- `artifact_lineage.yaml`: `.swarm-runs/failure-recovery-v1-validation/scenario-repo/repo/.artifacts/replay_run/supervisor/artifact_lineage.yaml`
- `final_gate.yaml`: `.swarm-runs/failure-recovery-v1-validation/final_gate.yaml`
- `recovery_decision.yaml`: `.swarm-runs/failure-recovery-v1-validation/scenario-repo/repo/.artifacts/replay_run/supervisor/recovery_decision.yaml`
- `replay_execution_trace.yaml`: `.swarm-runs/failure-recovery-v1-validation/scenario-repo/repo/.artifacts/replay_run/supervisor/replay_execution_trace.yaml`

## Real Docker Log

- `.swarm-runs/failure-recovery-v1-validation/real_worker_validation.log`
