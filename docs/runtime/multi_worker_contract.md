## Multi-worker Orchestration Contract

This document defines the minimum v1 supervisor contract for orchestrating multiple validated real Docker Codex workers.

### Scope

The supervisor contract covers:

- deterministic worker enumeration
- isolated branch and worktree allocation per worker
- per-worker artifact collection
- failure propagation into a final gate

The supervisor contract does not cover:

- merge policy details beyond emitting merge-gate inputs
- parallel execution guarantees
- dependency DAG scheduling
- long-term state sharing between workers

### Supervisor Input Contract

The supervisor receives a run specification with a stable `run_id` and an ordered worker list.

```yaml
run_id: multi_worker_validation
workers:
  - worker_id: W01
    task_id: hello_a
    branch: worker/W01-hello-a
    expected_artifact: agent_result.yaml
  - worker_id: W02
    task_id: hello_b
    branch: worker/W02-hello-b
    expected_artifact: agent_result.yaml
  - worker_id: W03
    task_id: hello_c
    branch: worker/W03-hello-c
    expected_artifact: agent_result.yaml
```

### Worker Execution Rules

For every worker in the input list, the supervisor must:

1. create a distinct git branch
2. create a distinct git worktree
3. launch the existing real worker runtime with that isolated branch/worktree
4. validate the worker artifact contract
5. capture the worker result without relying on stdout alone

The supervisor must not reuse a worktree path across workers in the same run.

The supervisor must not assign the same branch name to multiple workers in the same run.

### Failure Propagation

If any worker result reports a failed runtime contract, the supervisor must:

- mark that worker as failed
- keep the failure reason in structured output
- set `final_gate.passed=false`

Failure must never be inferred purely from logs. The worker runtime validation result is the source of truth.

### Cleanup Invariants

After the run completes, the supervisor must verify:

- root git status is clean
- no orphan worker worktrees remain
- no transient prompt files remain under `.agent-worktrees`

If cleanup invariants fail, the run must be marked failed even if all workers otherwise succeeded.
