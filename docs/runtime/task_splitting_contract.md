# Task Splitting Contract

`task_splitting_v1` turns one high-level task input into a deterministic split plan with explicit write ownership.

Input contract:

```yaml
task:
  id: runtime_task_splitting_demo
  goal: "Implement bounded validation script"
  constraints:
    - "Do not modify runtime worker code"
  expected_outputs:
    - "scripts/run_demo_validation.sh"
    - "reports/runtime/demo_validation_report.md"
  allowed_paths:
    - "scripts/"
    - "reports/runtime/"
    - "tests/"
```

Output contract:

```yaml
split_plan:
  schema_version: 1
  task_id: runtime_task_splitting_demo
  subtasks:
    -
      id: write_scripts_run_demo_validation
      role: worker
      goal: "Create executable artifact at scripts/run_demo_validation.sh"
      owned_paths:
        - scripts/run_demo_validation.sh
      read_paths:
        - reports/runtime/
        - src/
        - tests/
      dependencies: []
      expected_artifacts:
        - scripts/run_demo_validation.sh
      acceptance:
        - scripts/run_demo_validation.sh exists
        - scripts/run_demo_validation.sh is reproducible from the declared task input
        - task does not write outside declared owned_paths
```

Conflict rules enforced in v1:

- owned paths must stay within `allowed_paths`
- no two subtasks may own the same path
- no subtask may own a parent path of another subtask path
- dependencies must reference declared subtasks
- dependency cycles are rejected
- expected artifacts must stay within `owned_paths`

Planner rules in v1 are intentionally simple:

- one subtask is emitted per expected output
- subtasks are ordered by deterministic path class: `src|scripts`, then `tests`, then `reports`, then everything else
- each later phase depends on every earlier phase
- serialization is stable YAML with no timestamps
