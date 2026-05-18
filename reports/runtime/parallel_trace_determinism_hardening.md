# Parallel Trace Determinism Hardening

```yaml
phase: parallel_trace_determinism_hardening

status: ACCEPT

root_cause_classification:

  unordered_iteration: false

  future_completion_order: false

  filesystem_order_dependency: false

  timestamp_in_trace: false

  temp_path_nondeterminism: false

  shared_fixture_mutation: false

  cleanup_race: true

  validation_gate_race: true

root_cause:
  "Parallel subtask timeout classification used wall-clock elapsed time that started before adapter execution and ended after artifact collection, validation, and worktree cleanup. Under full-suite load, identical logical runs could cross `per_worker_timeout_seconds` because cleanup and post-execution validation latency drifted, flipping deterministic `ACCEPT` runs into `worker_timeout` / `REJECT` traces."

fixes:
  - "Scoped timeout measurement in `src/swarm_orchestrator/runtime/parallel_subtask_execution.py` to the adapter execution window only, excluding cleanup and post-execution validation latency from `worker_timeout` classification."
  - "Added `tests/runtime/test_parallel_trace_determinism.py` to lock repeated parallel traces, future completion order independence, filesystem write-order independence, concurrent cleanup isolation, and high-load determinism."
  - "Hardened cleanup-sensitive regression budgets to stay above real execution cost while remaining below synthetic cleanup delay, so the tests still fail against the old bug without becoming load-sensitive themselves."

determinism_guarantees:

  stable_parallel_trace: true

  stable_validation_trace: true

  stable_cleanup_behavior: true

  stable_artifact_visibility: true

validation:

  repeated_single_test_runs:
    passed

  repeated_full_suite_runs:
    passed

  dependency_dag_validation:
    failed_due_to_docker_unavailable

  failure_recovery_validation:
    failed_due_to_docker_unavailable

git_status_clean:
  true

remaining_risks:
  - "Real Docker validation remains unavailable in this WSL environment. `dependency_dag_validation` failed after its 168 embedded unittest cases passed because worker `W01` hit `CONTAINER_FAILURE` with `Docker runtime unavailable: The command 'docker' could not be found in this WSL 2 distro.`"
  - "The failure-recovery validation script also passed its 168 embedded unittest cases and replay scenarios, then failed only at `real Docker validation` for the same host-level Docker unavailability."
```

## Validation Notes

- Reproduction evidence before the fix:
  - `PYTHONPATH=src python3 -m unittest tests.test_parallel_subtask_execution.ParallelSubtaskExecutionTests.test_parallel_trace_is_deterministic -v` passed standalone.
  - The same trace drift reproduced under full `unittest discover` load and also during repeated standalone runs with concurrent background CPU load.
- Repeated single-test verification after the fix:
  - `30` consecutive reruns of `tests.test_parallel_subtask_execution.ParallelSubtaskExecutionTests.test_parallel_trace_is_deterministic` passed.
- Repeated full-suite verification after the fix:
  - `5` complete `PYTHONPATH=src python3 -m unittest discover -s tests -v` runs passed from the current code state.
- Sequential script validation after the fix:
  - `PYTHONPATH=src bash scripts/run_dependency_dag_validation.sh` completed its embedded unittest suite with `Ran 168 tests ... OK`, then stopped at the allowed Docker-unavailable gate.
  - `PYTHONPATH=src bash scripts/run_failure_recovery_validation.sh` completed its embedded unittest suite with `Ran 168 tests ... OK`, completed replay scenarios successfully, then stopped at the allowed Docker-unavailable gate.
