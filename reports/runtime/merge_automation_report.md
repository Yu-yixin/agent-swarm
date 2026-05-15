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

- `accept_branch_applies`: base branch fast-forwarded only for ACCEPT.
- `reject_branch_not_merged`: missing validation artifact keeps REJECT branch out of base.
- `needs_review_branch_not_merged`: multi-commit worker requires manual review and is not auto-merged.
- `dirty_repo_blocks_merge`: dirty worktree blocks restricted auto-merge.
- `conflict_blocks_merge`: conflict path fails loudly and preserves the original base ref.
