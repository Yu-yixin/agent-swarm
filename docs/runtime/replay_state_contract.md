# Replay State Contract

## Scope

This document defines how Failure Recovery v1 performs deterministic partial replay from persisted runtime state.

## Required Replay Inputs

Replay planning may read only:

```text
- run_state.yaml
- worker_state.yaml
- artifact_lineage.yaml
- dependency DAG contract input
```

Replay planning must not depend on:

```text
- raw stdout
- raw stderr
- prompt text heuristics
- human interpretation of prose logs
```

## Replay Decision Output

`recovery_decision.yaml` must contain:

```yaml
schema_version: v1
run_id:
source_run_id:
generated_at:
workers:
  <worker_id>:
    source_state:
    can_reuse_artifact:
    must_rerun_worker:
    must_block_downstream:
    reason:
summary:
  reusable_workers:
  rerun_workers:
  blocked_workers:
```

## Replay Planning Rules

For each worker in deterministic topological order:

```text
1. reuse artifacts only if the source worker state is `SUCCESS_TRUSTED`
2. reuse artifacts only if every upstream dependency is also reusable
3. otherwise mark the worker `must_rerun_worker=true`
4. mark all source-run downstream consumers as blocked for trust reuse when an upstream worker is not reusable
```

`INVALIDATED` semantics:

```text
- a previously successful worker becomes `INVALIDATED` when an upstream dependency must rerun
- invalidated workers must rerun before their downstream outputs can become trusted again
```

## Replay Execution Trace

`replay_execution_trace.yaml` must include:

```yaml
schema_version: v1
run_id:
source_run_id:
execution_layers:
reused_workers:
rerun_workers:
blocked_workers:
artifact_reuse:
```

Trace rules:

```text
- reused workers keep source-run artifacts immutable
- rerun workers write only into the new run artifact root
- deterministic layer ordering must match the validated DAG order
- replay trace is written even when the replay plan decides that every worker must rerun
```

## Replay Safety Rules

```text
- previous run artifacts are read-only inputs
- replay must stage reused artifacts into the new run artifact bus without mutating the source run
- final gate must surface recovery decision paths and replay summary counts
- replay success still requires cleanup invariants and clean git state
```
