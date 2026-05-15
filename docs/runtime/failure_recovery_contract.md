# Failure Recovery v1 Contract

## Scope

Failure Recovery v1 answers one question:

```text
After a failure, what runtime state is still trustworthy?
```

It does not introduce:

```text
- scheduler redesign
- distributed execution
- semantic memory
- automatic healing
- merge automation
```

## Recovery State Files

The supervisor must persist these machine-checkable files under:

```text
<artifact_root>/supervisor/
```

Required files:

```text
run_state.yaml
worker_state.yaml
artifact_lineage.yaml
recovery_decision.yaml
replay_execution_trace.yaml
```

## Worker Trust State Machine

Each worker must end in exactly one state:

```text
NOT_STARTED
RUNNING
SUCCESS_TRUSTED
FAILED_UNTRUSTED
BLOCKED_UPSTREAM
INVALIDATED
```

Allowed transitions:

```text
NOT_STARTED -> RUNNING
NOT_STARTED -> BLOCKED_UPSTREAM
RUNNING -> SUCCESS_TRUSTED
RUNNING -> FAILED_UNTRUSTED
SUCCESS_TRUSTED -> INVALIDATED
INVALIDATED -> RUNNING
```

Forbidden transitions:

```text
FAILED_UNTRUSTED -> SUCCESS_TRUSTED without a new replay run
BLOCKED_UPSTREAM -> SUCCESS_TRUSTED without a new replay run
FAILED_UNTRUSTED -> TRUSTED artifact emission
```

State meanings:

| State | Meaning |
| --- | --- |
| `NOT_STARTED` | Worker has not executed in the current run and no trusted replay decision has been applied |
| `RUNNING` | Worker started and its final trust state is not yet known |
| `SUCCESS_TRUSTED` | Worker completed and every replay-visible artifact is trusted |
| `FAILED_UNTRUSTED` | Worker failed or emitted invalid artifacts; nothing from it may be replayed |
| `BLOCKED_UPSTREAM` | Worker did not run because one or more dependencies were not trusted |
| `INVALIDATED` | A previously trusted worker output cannot be reused because an upstream dependency changed or must rerun |

Invariant:

```text
FAILED workers can never produce trusted artifacts.
```

## Run State Contract

`run_state.yaml` must include:

```yaml
schema_version: v1
run_id:
status:
base_branch:
artifact_root:
output_root:
frozen_base_ref:
started_at:
updated_at:
completed_at:
worker_count:
replay_source_run_id:
execution_layers:
cleanup:
```

Allowed `status` values:

```text
RUNNING
SUCCESS
FAILED
```

Rules:

```text
- the file is created before the first worker transition
- `status=RUNNING` survives interruption
- `updated_at` changes on every persisted worker transition
- `completed_at` is set only after final gate generation
```

## Recovery Decisions

`recovery_decision.yaml` is the authoritative replay input.

Per worker it must define:

```yaml
worker_id:
source_state:
can_reuse_artifact:
must_rerun_worker:
must_block_downstream:
reason:
```

Decision rules:

```text
- only `SUCCESS_TRUSTED` workers may produce `can_reuse_artifact=true`
- trusted workers from a different `frozen_base_ref` must be invalidated and rerun
- `FAILED_UNTRUSTED`, `BLOCKED_UPSTREAM`, `INVALIDATED`, `RUNNING`, and `NOT_STARTED` force `must_rerun_worker=true`
- any worker that cannot be reused forces `must_block_downstream=true` for source-run downstream trust evaluation
- replay decisions must be derivable only from persisted YAML state
```

## Recovery Invariants

Mandatory invariants:

```text
1. Untrusted artifacts must never enter replay.
2. Failed workers invalidate all downstream consumers.
3. Replay must only consume TRUSTED artifacts.
4. Partial replay must preserve deterministic ordering.
5. Recovery state must survive process interruption.
6. Replay must not mutate previous run artifacts.
7. final_gate must expose recovery decisions.
8. Recovery replay must end with clean git state.
```
