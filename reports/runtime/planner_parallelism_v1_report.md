# Planner Parallelism V1 Validation

## Result

- passed: true
- schema_version_2_verified: true
- planner_outputs_parallel_groups: true
- executor_validates_parallel_groups: true
- unsafe_parallel_groups_rejected_before_execution: true
- safe_parallel_groups_executed: true
- deterministic_plan_and_trace_verified: true
- final_gate_written: true

## Command

```bash
scripts/run_planner_parallelism_v1_validation.sh
```

## Artifacts

- .artifacts/planner_parallelism/supervisor/planner_parallel_groups.yaml
- .artifacts/planner_parallelism/supervisor/validated_execution_layers.yaml
- .artifacts/planner_parallelism/supervisor/parallel_safety_report.yaml
- .artifacts/planner_parallelism/supervisor/final_gate.yaml
- .swarm-runs/planner-parallelism-v1-validation/summary.json
- reports/runtime/planner_parallelism_v1_report.md
- reports/runtime/planner_parallelism_v1_matrix.yaml

## Final Gate

- status: ACCEPT
- planner_outputs_parallel_groups: true
- executor_validates_parallel_groups: true
- safe_parallel_groups_executed: true

## Safety Report

- status: ACCEPT
- group_count: 2
