phase: parallel_execution_v1_release_closeout

status: REJECT

primary_branch: main

release_tag: not_created

docker_environment:
  docker_desktop_running: true
  wsl_integration_enabled: true
  docker_precheck: passed

validation:
  targeted_parallel_tests: passed
  full_unittest_suite: passed
  dependency_dag_validation: passed
  failure_recovery_validation: failed

git_status_clean: true

release_ready: false

rollback:
  merge_revert: git revert -m 1 61b901016dc849ed32fabd5acd2aea5ee90b4e6b

remaining_risks:
  - "The release gate cannot proceed because `scripts/run_failure_recovery_validation.sh` hit embedded unittest failures before real recovery validation could complete."
  - "The failing tests were `test_invalid_metrics_records_failure` and `test_workers_stay_on_frozen_base_ref_after_base_branch_moves` inside the script-driven suite."
  - "Both failing tests passed when re-run individually, which points to suite-order or state-coupling behavior that must be investigated before creating the `parallel-execution-v1` tag."
