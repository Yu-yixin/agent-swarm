## Supervisor Artifact Contract

This document defines the machine-readable output emitted by the multi-worker supervisor.

### Primary Output

The supervisor writes `final_gate.yaml` as the final summary artifact for a run.

```yaml
status: success
run_id: multi_worker_validation
workers:
  W01:
    status: success
    artifact: agent_result.yaml
    codex_exit_code: 0
    container_exit_code: 0
  W02:
    status: success
    artifact: agent_result.yaml
    codex_exit_code: 0
    container_exit_code: 0
  W03:
    status: success
    artifact: agent_result.yaml
    codex_exit_code: 0
    container_exit_code: 0
final_gate:
  passed: true
```

### Required Top-level Fields

`final_gate.yaml` must include:

- `run_id`
- `passed`
- `worker_count`
- `success_count`
- `failure_count`
- `workers`
- `cleanup`

### Required Worker Fields

Every worker entry must include:

- `passed`
- `status`
- `artifact`
- `artifact_path`
- `codex_exit_code`
- `container_exit_code`
- `worker_branch`
- `failure_code`
- `failure_reason`

### Cleanup Block

The `cleanup` block must include:

- `git_status_clean`
- `orphan_worktrees`
- `temp_prompt_files`

### Success Semantics

The supervisor may set `passed=true` only when:

1. every worker result reports `ok=true`
2. every worker artifact path is distinct
3. every worker branch name is distinct
4. cleanup invariants are clean

### Failure Semantics

The supervisor must set `passed=false` if any of the following are true:

- a worker artifact is missing
- a worker Codex exit code is non-zero
- a worker container exit code is non-zero
- duplicate worker artifact paths are detected
- duplicate worker branch names are detected
- root git status is dirty after completion
- orphan worktrees or transient prompt files remain
