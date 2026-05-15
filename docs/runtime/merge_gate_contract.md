# Merge Gate Contract

## Scope

Merge Gate v1 decides whether trusted runtime outputs are eligible for integration.

Restricted Auto-Merge v0 is a narrow follow-on path. It may apply only when the merge gate says the run is trusted and the repository is still in a safe shape for automation.

## Artifacts

The supervisor writes:

```text
.artifacts/<run_id>/supervisor/merge_gate.yaml
.artifacts/<run_id>/supervisor/auto_merge_result.yaml
```

## Merge Gate Rules

`merge_gate.yaml` must be derived from persisted runtime state only.

Minimum inputs:

```text
- frozen runtime base ref
- current base branch ref
- per-worker validation reports
- per-worker trust state
- per-worker commit metadata
```

Required rules:

```text
- failed or blocked workers are never merge-ready
- missing validation reports are never merge-ready
- missing worker commit metadata is never merge-ready
- merge readiness is evaluated after cleanup verification
- merge readiness is independent from task splitting
```

## Restricted Auto-Merge v0

Restricted auto-merge is opt-in.

It may run only when all of the following are true:

```text
- auto-merge was explicitly requested
- merge_gate.ready=true
- merge_gate.auto_merge_safe=true
- current checked out branch equals base_branch
- git status is clean
- current base branch ref still matches frozen_base_ref
- every merge-producing worker has at most one commit
```

Behavior:

```text
- zero-commit workers are treated as no-op workers
- one-commit workers are cherry-picked in deterministic DAG order
- any cherry-pick failure must abort the cherry-pick sequence and write a blocking result
```

Forbidden:

```text
- switching branches implicitly
- auto-merging when base drifted after runtime freeze
- auto-merging multi-commit worker histories in v0
- implementing task splitting in this phase
```
