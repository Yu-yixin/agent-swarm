# Topological Scheduler Contract

`dependency-dag-v1` requires the supervisor to schedule workers from an explicit topological DAG.

## Required Scheduling Behavior

For:

```text
W01 -> W02/W03 -> W04
```

the runtime must enforce:

```text
1. W01 runs first
2. W02 and W03 start only after W01 succeeds
3. W04 starts only after W02 and W03 succeed
4. failed upstream workers block downstream execution
```

## Required Properties

- blocked workers remain pending until dependencies succeed or an upstream failure blocks them
- independent workers in the same execution layer may run concurrently
- scheduler decisions must be deterministic and replayable from DAG input plus worker outcomes
- skipped downstream workers must record a deterministic failure reason

## Required Trace

The supervisor writes:

```text
.artifacts/<run_id>/supervisor/dag_execution_trace.yaml
```

Example:

```yaml
run_id: dependency_dag_validation

execution_order:
  - W01
  - W02
  - W03
  - W04

worker_states:
  W01:
    state: success
  W02:
    state: success
  W03:
    state: success
  W04:
    state: success
```

## Forbidden

- starting a worker before every declared dependency is ready
- silently skipping downstream workers without a recorded reason
- inferring dependency readiness from undeclared side effects
