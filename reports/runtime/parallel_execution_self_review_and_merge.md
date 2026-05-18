# Parallel Execution Self Review And Merge

```yaml
phase: parallel_execution_self_review_and_merge
source_branch: feature/planner-driven-parallel-execution-v1
review_branch: chore/parallel-execution-self-review-and-merge
target_branch: main

decision: REJECT

implementation_review:
  planner_layers_drive_parallelism: true
  system_parallel_worker_limit_present: true
  default_limit_is_4: true
  cross_layer_execution_forbidden: true
  same_layer_execution_parallel: true
  worker_threads_do_not_write_recovery_state: true
  worker_threads_do_not_mutate_completed_summaries: true
  main_thread_commits_results_in_layer_order: true
  failure_blocks_downstream_layers: true

test_review:
  default_serial_compatibility: true
  planner_layer_driven_parallelism: true
  system_parallel_limit: true
  same_layer_snapshot_isolation: true
  failure_blocks_downstream: true
  deterministic_commit_order: true
  old_scheduler_assertions_updated: true

closeout_honesty_review:
  docker_failure_not_marked_passed: true
  failure_recovery_script_not_marked_passed: true
  known_risks_explicit: true
  git_status_clean_recorded: true
  accept_status_has_conditions: true

validation:
  targeted_parallel_tests: passed
  full_unittest_suite: passed
  replay_hardening_tests: passed
  runtime_freeze_tests: passed
  parallel_subtask_tests: passed
  topological_scheduler_tests: passed
  dependency_dag_validation: failed
  failure_recovery_validation: failed_with_exact_recorded_reason

merge_policy:
  merge_allowed: false
  reason: "Target branch `main` is not present locally or on `origin`, and `scripts/run_dependency_dag_validation.sh` failed on the review branch with embedded unittest failures instead of the allowed docker-unavailable outcome."

known_risks:
  - "The repository currently has no local `main` branch and no `origin/main` ref, so the requested merge target cannot be pulled or merged safely."
  - "`scripts/run_dependency_dag_validation.sh` failed on the review branch after its embedded unittest discover run reported `test_missing_artifact_marks_final_gate_failed` and `test_executor_accepts_safe_parallel_groups` failures."
  - "`scripts/run_failure_recovery_validation.sh` failed on the review branch after its embedded unittest discover run reported `test_executor_accepts_safe_parallel_groups` as `REJECT` instead of `ACCEPT`."

rollback_plan:
  command: "git revert -m 1 <merge_commit_sha>"
```

## Implementation Review

- `planner_layers_drive_parallelism`: `true`
  - `MultiWorkerSupervisorRequest` exposes `parallel_execution` and `system_parallel_worker_limit`, while `_layer_parallelism()` derives actual concurrency from the current execution layer size and the system limit in [multi_worker.py](/mnt/c/Users/yuyix/Desktop/agent-swarm/src/swarm_orchestrator/runtime/multi_worker.py:27) and [multi_worker.py](/mnt/c/Users/yuyix/Desktop/agent-swarm/src/swarm_orchestrator/runtime/multi_worker.py:135).
- `system_parallel_worker_limit_present`: `true`
  - Request contract and effective-limit helper are present in [multi_worker.py](/mnt/c/Users/yuyix/Desktop/agent-swarm/src/swarm_orchestrator/runtime/multi_worker.py:41) and [multi_worker.py](/mnt/c/Users/yuyix/Desktop/agent-swarm/src/swarm_orchestrator/runtime/multi_worker.py:135).
- `default_limit_is_4`: `true`
  - The default is defined as `DEFAULT_SYSTEM_PARALLEL_WORKER_LIMIT = 4` in [multi_worker.py](/mnt/c/Users/yuyix/Desktop/agent-swarm/src/swarm_orchestrator/runtime/multi_worker.py:23).
- `cross_layer_execution_forbidden`: `true`
  - `_run_dag()` iterates `for layer_index, layer in enumerate(dag.execution_layers)` and only advances after the current layer has fully collected and committed its results in [multi_worker.py](/mnt/c/Users/yuyix/Desktop/agent-swarm/src/swarm_orchestrator/runtime/multi_worker.py:377).
- `same_layer_execution_parallel`: `true`
  - Same-layer runnables use `ThreadPoolExecutor(max_workers=layer_parallelism)` in [multi_worker.py](/mnt/c/Users/yuyix/Desktop/agent-swarm/src/swarm_orchestrator/runtime/multi_worker.py:455).
- `worker_threads_do_not_write_recovery_state`: `true`
  - Recovery writes happen through `mark_worker_running()`, `_record_worker_result_commit()`, and `_record_blocked_worker_commit()` on the main thread in [multi_worker.py](/mnt/c/Users/yuyix/Desktop/agent-swarm/src/swarm_orchestrator/runtime/multi_worker.py:444), [multi_worker.py](/mnt/c/Users/yuyix/Desktop/agent-swarm/src/swarm_orchestrator/runtime/multi_worker.py:500), and [multi_worker.py](/mnt/c/Users/yuyix/Desktop/agent-swarm/src/swarm_orchestrator/runtime/multi_worker.py:492), while `_run_worker()` only returns a `WorkerSummary` in [multi_worker.py](/mnt/c/Users/yuyix/Desktop/agent-swarm/src/swarm_orchestrator/runtime/multi_worker.py:535).
- `worker_threads_do_not_mutate_completed_summaries`: `true`
  - Each layer freezes `completed_snapshot = deepcopy(worker_summaries)` and a `completed_workers_snapshot` before worker execution in [multi_worker.py](/mnt/c/Users/yuyix/Desktop/agent-swarm/src/swarm_orchestrator/runtime/multi_worker.py:378).
- `main_thread_commits_results_in_layer_order`: `true`
  - Futures are awaited into `layer_summaries` by declared `runnable_specs` order, then committed by iterating the planner `layer` order in [multi_worker.py](/mnt/c/Users/yuyix/Desktop/agent-swarm/src/swarm_orchestrator/runtime/multi_worker.py:472) and [multi_worker.py](/mnt/c/Users/yuyix/Desktop/agent-swarm/src/swarm_orchestrator/runtime/multi_worker.py:475).
- `failure_blocks_downstream_layers`: `true`
  - Any non-success in `layer_failures` triggers `_block_downstream_layers(...)` and breaks later-layer execution in [multi_worker.py](/mnt/c/Users/yuyix/Desktop/agent-swarm/src/swarm_orchestrator/runtime/multi_worker.py:507).

## Test Review

- `default_serial_compatibility`: `true`
  - `test_parallel_execution_false_preserves_serial_execution` asserts `probe.max_running == 1` and recovery outputs exist in [test_multi_worker_parallel_execution.py](/mnt/c/Users/yuyix/Desktop/agent-swarm/tests/runtime/test_multi_worker_parallel_execution.py:201).
- `planner_layer_driven_parallelism`: `true`
  - `test_planner_layers_drive_same_layer_parallelism_without_cross_layer_leakage` checks `execution_layers == (("A",), ("B", "C", "D"), ("E",))` and verifies `E` starts after layer 2 completes in [test_multi_worker_parallel_execution.py](/mnt/c/Users/yuyix/Desktop/agent-swarm/tests/runtime/test_multi_worker_parallel_execution.py:224).
- `system_parallel_limit`: `true`
  - `test_system_parallel_worker_limit_caps_same_layer_concurrency` asserts `max_running <= 4` and `>= 2` in [test_multi_worker_parallel_execution.py](/mnt/c/Users/yuyix/Desktop/agent-swarm/tests/runtime/test_multi_worker_parallel_execution.py:259).
- `same_layer_snapshot_isolation`: `true`
  - `test_same_layer_workers_only_see_previous_layer_snapshot` verifies same-layer workers only receive `A/shared.txt` in their staged dependency inputs in [test_multi_worker_parallel_execution.py](/mnt/c/Users/yuyix/Desktop/agent-swarm/tests/runtime/test_multi_worker_parallel_execution.py:273).
- `failure_blocks_downstream`: `true`
  - `test_failed_same_layer_worker_blocks_all_downstream_layers` asserts downstream `D` is blocked and never starts in [test_multi_worker_parallel_execution.py](/mnt/c/Users/yuyix/Desktop/agent-swarm/tests/runtime/test_multi_worker_parallel_execution.py:304).
- `deterministic_commit_order`: `true`
  - Artifact lineage producer order is asserted in [test_multi_worker_parallel_execution.py](/mnt/c/Users/yuyix/Desktop/agent-swarm/tests/runtime/test_multi_worker_parallel_execution.py:251), and deterministic trace order remains asserted in [test_topological_scheduler.py](/mnt/c/Users/yuyix/Desktop/agent-swarm/tests/test_topological_scheduler.py:106).
- `old_scheduler_assertions_updated`: `true`
  - Replay and topological tests now assert layered launch ordering with set-based same-layer checks in [test_replay_hardening.py](/mnt/c/Users/yuyix/Desktop/agent-swarm/tests/runtime/replay/test_replay_hardening.py:74) and [test_topological_scheduler.py](/mnt/c/Users/yuyix/Desktop/agent-swarm/tests/test_topological_scheduler.py:73).

## Validation Review

- `PYTHONPATH=src python3 -m unittest tests.runtime.test_multi_worker_parallel_execution -v`
  - Result: `passed`
- `PYTHONPATH=src python3 -m unittest discover -s tests -v`
  - Result: `passed`
  - Evidence: `Ran 163 tests in 1019.369s`, `OK`
- `PYTHONPATH=src python3 -m unittest tests.runtime.replay.test_replay_hardening -v`
  - Result: `passed`
- `PYTHONPATH=src python3 -m unittest tests.test_runtime_freeze -v`
  - Result: `passed`
- `PYTHONPATH=src python3 -m unittest tests.test_parallel_subtask_execution -v`
  - Result: `passed`
- `PYTHONPATH=src python3 -m unittest tests.test_topological_scheduler -v`
  - Result: `passed`
- `PYTHONPATH=src bash scripts/run_dependency_dag_validation.sh`
  - Result: `failed`
  - Exact failure reason: its embedded `python3 -m unittest discover -s tests -v` run failed with `test_missing_artifact_marks_final_gate_failed` at [test_multi_worker_supervisor.py](/mnt/c/Users/yuyix/Desktop/agent-swarm/tests/test_multi_worker_supervisor.py:59) and `test_executor_accepts_safe_parallel_groups` at [test_planner_parallelism.py](/mnt/c/Users/yuyix/Desktop/agent-swarm/tests/test_planner_parallelism.py:97).
- `PYTHONPATH=src bash scripts/run_failure_recovery_validation.sh`
  - Result: `failed_with_exact_recorded_reason`
  - Exact failure reason: its embedded `python3 -m unittest discover -s tests -v` run failed with `test_executor_accepts_safe_parallel_groups` at [test_planner_parallelism.py](/mnt/c/Users/yuyix/Desktop/agent-swarm/tests/test_planner_parallelism.py:97).

## Final Reconciliation

```yaml
final_reconciliation:
  superseded_by: parallel_execution_v1_release_closeout.md
  final_release_status: ACCEPT
  release_tag: parallel-execution-v1
  release_commit: b4a83c3b09860175a74566ded75cb816b006d999
```

## Merge Decision

- `REJECT`
- Merge is blocked for two independent reasons:
  - the requested target branch `main` is unavailable in this repository (`refs/heads/main` and `refs/remotes/origin/main` are both missing)
  - `scripts/run_dependency_dag_validation.sh` did not fail in an allowed way on the review branch
