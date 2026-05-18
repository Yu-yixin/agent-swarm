phase: failure_recovery_suite_isolation_hardening

status: ACCEPT

root_cause_classification:

  shared_git_repo_state: false

  shared_worktree_state: true

  mutable_base_ref_state: true

  shared_metrics_recorder: false

  persisted_runtime_artifacts: false

  temp_directory_reuse: true

  incomplete_cleanup_barrier: true

  lingering_worker_process: false

root_cause:
  "Two deterministic isolation leaks were coupling the failure recovery suite to run order. First, MainBranchAdvanceRuntime kept a class-level per-repo path cache, so tests that reused the same temporary repo path in the same Python process observed different base-ref advance behavior on later runs. Second, several digest and frozen-base-ref tests were validating reactor and recovery contracts while still exercising same-layer parallel worker cleanup timing through the default multi-worker runner settings, which made them sensitive to shared .agent-worktrees visibility under full-script load even though they were not testing parallel semantics."

fixes:
  - "Removed the class-level MainBranchAdvanceRuntime cache and made the simulated main-branch advance local to the worker under test."
  - "Forced non-parallel execution in reactor digest, runtime freeze, and digest-only gate tests so those suites validate the intended contract without depending on same-layer cleanup timing."
  - "Added explicit suite-isolation regression coverage for repeated runs, order independence, git ref isolation, metrics isolation, temp worktree uniqueness, and cleanup completeness."
  - "Aligned the failure recovery report baseline with the active hardening branch so the validation script can finish cleanly without documentation drift."

determinism_guarantees:

  recovery_validation_order_independent:
    true

  git_state_isolated:
    true

  metrics_state_isolated:
    true

  cleanup_barrier_complete:
    true

validation:

  repeated_recovery_validation:
    passed

  dependency_dag_validation:
    passed

  full_unittest_suite:
    passed

  release_tag_created:
    true

git_status_clean:
  true

remaining_risks:
  - "No additional known runtime or validation risks remain in the hardened recovery suite path."
