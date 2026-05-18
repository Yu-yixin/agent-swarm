# System Overview

## Summary

`agent-swarm` v1 consists of four cooperating planes:

1. CLI and package surface
2. Execution runtime
3. Cognition governance layer
4. Validation and evidence layer

The repository is intentionally local-first and deterministic. The planner can propose work, but execution remains validation-gated and bounded by explicit contracts.

## 1. CLI And Package Surface

Primary entrypoints:

- `run`
- `task-split-plan`
- `planner-executor-run`

The CLI supports three main workflows:

- dry-run planning from a product request
- deterministic task splitting
- validated execution from a split plan or orchestration spec

## 2. Execution Runtime

The runtime is implemented in `src/swarm_orchestrator/runtime/` and surrounding core modules such as:

- `orchestrator.py`
- `worktree.py`
- `validation.py`
- `runtime/multi_worker.py`
- `runtime/planner_executor.py`
- `runtime/parallel_subtask_execution.py`
- `runtime/replay/planner.py`

Core runtime properties:

- every worker executes in an isolated worktree
- repository cleanliness is enforced by default
- dependency order is explicit and deterministic
- downstream execution is blocked when upstream validation fails
- replay and recovery are state-driven rather than log-heuristic driven

## 3. Cognition Governance Layer

The cognition layer lives under `agent-swarm-cognition/` and is governed by contracts in `docs/governance/`.

It exists to:

- keep runtime concepts explainable
- prevent runtime-source graphification
- enforce unresolved-link governance
- keep planner-driven cognition fill inside approved scope

Important trust boundary:

- runtime source files are authoritative for behavior
- cognition notes explain and constrain interpretation
- cognition notes do not replace runtime source truth

## 4. Validation And Evidence Layer

Validation is distributed across:

- `tests/`
- `agent-swarm-cognition/scripts/validate_unresolved_node_governance.sh`
- `reports/runtime/`
- `reports/cognition/`

Evidence lands in four places, depending on purpose:

- `.swarm-runs/` for ephemeral run outputs
- `.artifacts/` for ephemeral dependency and supervisor artifacts
- `reports/runtime/` for tracked runtime evidence
- `reports/cognition/` for tracked cognition evidence

The v1 release-preparation layer adds:

- `reports/release/release_validation.md`
- `reports/release/environment_requirements.md`
- `reports/release/v1_release_scope.md`

## Trust Boundaries

The repository enforces these v1 boundaries:

- planner output is advisory, not automatically trusted
- executor validates before running
- workers are isolated from the root repository state
- final gate decisions must be machine-checkable
- cognition planner output cannot expand note scope by improvisation
- runtime sources and runtime artifacts cannot be silently promoted into graph nodes

## What v1 Does Not Attempt

v1 does not attempt:

- distributed worker orchestration
- persistent semantic memory
- recursive autonomous swarms
- ontology expansion during release freeze
- marketing-driven or roadmap-only architecture claims

