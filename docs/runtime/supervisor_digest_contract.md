# Supervisor Digest-Only Contract

The supervisor final gate consumes reactor output only. After the reactor is introduced, the supervisor must not read raw worker artifacts on the gate code path.

## Input

The supervisor reads:

```text
.artifacts/<run_id>/reactor/supervisor_digest.yaml
```

## Output

The supervisor writes:

```text
.artifacts/<run_id>/supervisor/final_gate.yaml
```

## Required `final_gate.yaml` Schema

```yaml
schema_version: v1
run_id: <run_id>
passed: true

source:
  type: reactor_digest
  path: .artifacts/<run_id>/reactor/supervisor_digest.yaml

worker_count: 3
success_count: 3
failure_count: 0

blocking_failures: []

cleanup:
  git_status_clean: true
  orphan_worktrees: false
  temp_prompt_files: false

merge:
  gate_path: .artifacts/<run_id>/supervisor/merge_gate.yaml
  result_path: .artifacts/<run_id>/supervisor/auto_merge_result.yaml
  ready: true
  auto_merge_enabled: false
  auto_merge_safe: true
  mode: noop
  committed_workers: []
  noop_workers: [W01, W02, W03]
  applied: false
  status: not_requested
  blockers: []
```

## Failure Codes

- `REACTOR_DIGEST_MISSING`
- `REACTOR_DIGEST_INVALID`
- `AUTO_MERGE_NOT_APPLIED`

## Gate Rules

- the supervisor must generate `final_gate.yaml` only from the reactor digest plus cleanup checks
- missing reactor digest fails deterministically with `REACTOR_DIGEST_MISSING`
- invalid reactor digest fails deterministically with `REACTOR_DIGEST_INVALID`
- raw worker outputs are forbidden inputs for the supervisor gate path
- merge readiness is summarized from the persisted merge gate artifacts
- if restricted auto-merge was explicitly requested and did not apply, the final gate must fail with `AUTO_MERGE_NOT_APPLIED`
