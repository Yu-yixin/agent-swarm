# Merge Automation Report

- Branch: `feature/failure-recovery-v1`
- Scope: `merge gate v1 + restricted auto-merge v0`

## Commands

- `PYTHONPATH=src python3 -m unittest tests.test_merge_automation tests.test_runtime_freeze tests.test_final_gate_dag_validation tests.test_supervisor_digest_only_gate -v`
- `scripts/run_merge_automation_validation.sh`

## Scenario Matrix

- `accept_branch_applies`: `pass`
- `conflict_blocks_merge`: `pass`
- `dirty_repo_blocks_merge`: `pass`
- `missing_validation_artifact_blocks_merge`: `pass`
- `needs_review_branch_not_merged`: `pass`
- `reject_branch_not_merged`: `pass`

## Required Outputs

- `reports/runtime/merge_automation_report.md`
- `reports/runtime/merge_automation_matrix.yaml`
- `.swarm-runs/merge-automation-validation/accept/repo/.artifacts/accept_run/supervisor/merge_gate.yaml`
- `.swarm-runs/merge-automation-validation/accept/repo/.artifacts/accept_run/supervisor/auto_merge_result.yaml`

## Evidence

- `accept_before_sha=4ae573bf552c4bc998e56bbdc7e2d3ef44b3b6f1`
- `accept_after_sha=ac978c1ed2db3495dde7faece25ce59986cf92cd`
- `reject_after_sha=499490658109fd3da27285fc81c92f6d2399d35a`
- `needs_review_after_sha=ceaf393cb76eea4f6fc6d0d09aa38225373c32d0`
- `conflict_after_sha=2210941c3528964f63974aec6c649adc5357e293`
