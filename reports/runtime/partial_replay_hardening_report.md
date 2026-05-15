# Partial Replay Hardening Report

- Branch: `feature/failure-recovery-v1`
- Scope: `partial replay hardening v1`

## Commands

- `PYTHONPATH=src python3 -m unittest tests.runtime.recovery.test_failure_recovery tests.runtime.replay.test_recovery_planner tests.runtime.replay.test_replay_hardening tests.runtime.state.test_recovery_state -v`
- `scripts/run_partial_replay_hardening_validation.sh`

## Scenario Matrix

- `final_git_status_clean`: `pass`
- `old_run_artifacts_not_mutated`: `pass`
- `repeated_replay_trace_stable`: `pass`
- `stale_artifact_rejected`: `pass`
- `trusted_artifact_reused_only_when_lineage_matches`: `pass`
- `untrusted_artifact_not_reused`: `pass`

## Required Outputs

- `reports/runtime/partial_replay_hardening_report.md`
- `reports/runtime/partial_replay_hardening_matrix.yaml`
- `.swarm-runs/partial-replay-hardening-validation/scenario-repo/repo/.artifacts/replay_run/supervisor/replay_execution_trace.yaml`
- `.swarm-runs/partial-replay-hardening-validation/scenario-repo/repo/.artifacts/replay_run/supervisor/recovery_decision.yaml`

## Evidence

- `launch_log_one=['W02', 'W04']`
- `launch_log_two=['W02', 'W04']`
- `stale_launch_log=['W01', 'W02', 'W03', 'W04']`
- `lineage_recovery_decision_reason=trusted source worker invalidated because artifact lineage is incomplete or untrusted`
- `untrusted_recovery_decision_reason=trusted source worker invalidated because artifact lineage is incomplete or untrusted`
