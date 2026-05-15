# Planner Executor Integration V1 Validation

## Result

- passed: true
- high_level_task_to_final_gate_verified: true
- planner_output_contract_matches_executor_input_contract: true
- invalid_split_plan_rejected_before_execution: true
- deterministic_trace_verified: true
- idempotency_verified: true
- typed_failure_reasons_present: true

## Command

```bash
scripts/run_planner_executor_integration_v1_validation.sh
```

## Artifacts

- .artifacts/planner_executor/supervisor/high_level_task.yaml
- .artifacts/planner_executor/supervisor/split_plan.yaml
- .artifacts/planner_executor/supervisor/subtask_execution_trace.yaml
- .artifacts/planner_executor/supervisor/final_gate.yaml
- .swarm-runs/planner-executor-integration-v1-validation/summary.json
- reports/runtime/planner_executor_integration_v1_report.md
- reports/runtime/planner_executor_integration_v1_matrix.yaml

## Final Gate

- status: ACCEPT
- task_id: runtime_task_splitting_demo
- planner_output_contract_matches_executor_input_contract: true
- entry_count: 3
