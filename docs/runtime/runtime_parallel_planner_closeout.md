# Runtime Parallel Planner Closeout

This document summarizes the accepted runtime evolution from deterministic task splitting to validated planner-proposed parallel execution.

## Current State

At commit `a54c8ac451897bd5d3bb7a0d9206b93c6fc1336e`, the runtime supports this end-to-end control loop:

```text
high_level_task
  -> deterministic planner
  -> validated split_plan
  -> isolated subtask execution
  -> validated parallel-safe execution layers
  -> deterministic final_gate
```

Planner-produced parallel metadata is now supported, but it is not trusted. The executor validates dependency order, ownership overlap, schema version, and group safety before any parallel work starts.

## Accepted Evolution

| Stage | Branch | Commit | Status | What was accepted |
| --- | --- | --- | --- | --- |
| Task splitting v1 baseline | `feature/task-splitting-v1` | `1cd0951ca70246aac6fc162f40de64ec059951c3` | ACCEPT | Deterministic split plans, ownership conflict detection, dependency cycle detection, artifact ownership validation |
| Subtask execution v1 baseline | `feature/subtask-execution-v1` | `a55c308ac146ffe54fec04fd02a1efdabac4036b` | ACCEPT | Serial dependency-ordered execution, expected artifact validation, ownership enforcement, failure skip behavior, final gate output |
| Planner to executor integration v1 | `feature/planner-to-executor-integration-v1` | `018fc5361c35a7a6a5cda330fe8f6958c1cf2953` | ACCEPT | High-level task to split plan to serial executor to final gate, contract compatibility checks, deterministic execution trace, idempotent rerun behavior |
| Subtask isolation v1 | `feature/subtask-isolation-v1` | `5703bcdc8a0627836e4c8341061a692eaaa8fd29` | ACCEPT | Per-subtask isolated workspaces, explicit artifact copy-back, ownership checks inside isolated execution, cleanup verification, supervisor workspace protection |
| Parallel subtask execution v1 | `feature/parallel-subtask-execution-v1` | `151ac780175939ec41e609cc1a901b8840b4b544` | ACCEPT | Dependency-safe parallel layers, ownership overlap rejection before execution, bounded worker limits, downstream skip after failure, deterministic parallel trace |
| Planner parallelism v1 | `feature/planner-parallelism-v1` | `a54c8ac451897bd5d3bb7a0d9206b93c6fc1336e` | ACCEPT | Planner schema v2 parallel groups, executor-side safety validation, safe group execution, unsafe group rejection before launch, deterministic plan and trace |

## Validation Evidence

### Baseline evidence

- Task splitting v1:
  - `reports/runtime/task_splitting_v1_report.md`
  - `reports/runtime/task_splitting_v1_matrix.yaml`
  - `.swarm-runs/task-splitting-v1-validation/task_splitting_summary.json`
- Subtask execution v1:
  - `reports/runtime/subtask_execution_v1_report.md`
  - `reports/runtime/subtask_execution_v1_matrix.yaml`
  - `.artifacts/subtask_execution/supervisor/subtask_execution_trace.yaml`
  - `.artifacts/subtask_execution/supervisor/subtask_results.yaml`
  - `.artifacts/subtask_execution/supervisor/final_gate.yaml`
  - `.swarm-runs/subtask-execution-v1-validation/subtask_execution_summary.json`

### Phase 1 evidence

- Report:
  - `reports/runtime/planner_executor_integration_v1_report.md`
  - `reports/runtime/planner_executor_integration_v1_matrix.yaml`
- Artifacts:
  - `.artifacts/planner_executor/supervisor/high_level_task.yaml`
  - `.artifacts/planner_executor/supervisor/split_plan.yaml`
  - `.artifacts/planner_executor/supervisor/subtask_execution_trace.yaml`
  - `.artifacts/planner_executor/supervisor/final_gate.yaml`
  - `.swarm-runs/planner-executor-integration-v1-validation/summary.json`
- Accepted checks:
  - high-level task to final gate verified
  - planner output contract matches executor input contract
  - invalid split plan rejected before execution
  - deterministic trace verified
  - idempotency verified
  - typed failure reasons present

### Phase 2 evidence

- Report:
  - `reports/runtime/subtask_isolation_v1_report.md`
  - `reports/runtime/subtask_isolation_v1_matrix.yaml`
- Artifacts:
  - `.artifacts/subtask_isolation/supervisor/isolation_trace.yaml`
  - `.artifacts/subtask_isolation/supervisor/artifact_collection.yaml`
  - `.artifacts/subtask_isolation/supervisor/final_gate.yaml`
  - `.swarm-runs/subtask-isolation-v1-validation/summary.json`
- Accepted checks:
  - each subtask has an isolated workspace
  - artifacts are explicitly collected back to the supervisor
  - ownership violations are enforced
  - supervisor workspace is not polluted
  - cleanup is verified
  - reruns are idempotent

### Phase 3 evidence

- Report:
  - `reports/runtime/parallel_subtask_execution_v1_report.md`
  - `reports/runtime/parallel_subtask_execution_v1_matrix.yaml`
- Artifacts:
  - `.artifacts/parallel_subtask_execution/supervisor/execution_layers.yaml`
  - `.artifacts/parallel_subtask_execution/supervisor/parallel_execution_trace.yaml`
  - `.artifacts/parallel_subtask_execution/supervisor/subtask_results.yaml`
  - `.artifacts/parallel_subtask_execution/supervisor/final_gate.yaml`
  - `.swarm-runs/parallel-subtask-execution-v1-validation/summary.json`
- Accepted checks:
  - parallel layers computed from dependency structure
  - dependent subtasks wait for parents
  - ownership overlap is rejected before execution
  - max worker and timeout limits are enforced
  - downstream layers are skipped after dependency failure
  - parallel trace is deterministic

### Phase 4 evidence

- Report:
  - `reports/runtime/planner_parallelism_v1_report.md`
  - `reports/runtime/planner_parallelism_v1_matrix.yaml`
- Artifacts:
  - `.artifacts/planner_parallelism/supervisor/planner_parallel_groups.yaml`
  - `.artifacts/planner_parallelism/supervisor/validated_execution_layers.yaml`
  - `.artifacts/planner_parallelism/supervisor/parallel_safety_report.yaml`
  - `.artifacts/planner_parallelism/supervisor/final_gate.yaml`
  - `.swarm-runs/planner-parallelism-v1-validation/summary.json`
- Accepted checks:
  - schema version 2 is used when planner parallel groups are present
  - planner outputs parallel groups
  - executor validates parallel groups before execution
  - unsafe groups are rejected before launch
  - safe groups execute
  - plan and execution trace are deterministic
  - final gate is written

## Runtime Boundaries

The current runtime intentionally enforces these boundaries:

- The planner is untrusted. Parallel group metadata is advisory until the executor validates it.
- Workers are untrusted. Each worker must stay within owned paths, produce declared artifacts, and pass post-execution validation.
- Parallel execution requires isolated workspaces. Shared mutable execution is not allowed in the accepted path.
- Ownership overlap is rejected before execution, not merely logged after the fact.
- Resource limits are required for parallel execution. Max workers and per-worker timeouts are part of the runtime contract.
- Final gate acceptance is deterministic and based on structured artifacts rather than informal logs.
- Reruns must be replay-safe and must not dirty the repository.

## What Is Not Implemented

The accepted system does not yet include:

- distributed runtime execution
- planner-trusted execution without validator checks
- retries for failed workers
- speculative execution
- semantic scheduling or semantic retrieval
- persistent memory
- recursive swarm behavior
- planner-driven resource scheduling beyond validated `parallel_group` hints

These absences are deliberate. They preserve a narrow trust boundary while the core planner-to-executor pipeline remains explainable and deterministic.

## Operational Notes

- The primary runtime transition is complete: serial planning/execution now scales to validated isolated parallel execution.
- The strongest safety invariant carried through every accepted phase is pre-execution rejection of unsafe plans.
- Phase 4 validation also surfaced a runtime cleanup false positive in environments where `docker` is unavailable in WSL. That check was fixed in the accepted Phase 4 commit so docker probe failures no longer masquerade as live-container cleanup failures.

## Recommended Next Directions

1. Freeze this closeout and use it as the handoff reference for future runtime work.
2. If parallel execution needs to expand, add retry behavior only with typed failure propagation, deterministic replay rules, and explicit validation evidence.
3. If planner output needs to become richer, extend the split plan contract with executor-validated metadata instead of widening planner trust.
4. If the runtime needs to scale across machines, introduce distributed execution as a separate phase with the same isolation, artifact, observability, and final gate guarantees.
5. Keep semantic scheduling, persistent memory, and recursive swarm behavior deferred until they can preserve the current determinism and trust boundaries.

## Closeout Summary

The runtime roadmap goal is met for the accepted scope:

```text
task splitting
  -> serial execution
  -> subtask isolation
  -> dependency-safe parallel execution
  -> planner-proposed but executor-validated parallel groups
```

The resulting system is ready for future expansion, but only on top of the current guarantees: deterministic planning, isolated execution, pre-execution safety validation, typed failure reporting, structured trace artifacts, and clean-repo idempotent reruns.
