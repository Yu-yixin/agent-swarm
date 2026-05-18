# Ontology

## Scope

- This phase maps only `current-system-structure/`.
- This phase does not build `knowledge/`, `learning/`, `reflection/`, semantic memory, or autonomous note generation.
- The ontology is repository-grounded and runtime-grounded.

## Allowed Node Kinds

- `baseline`
- `entity`
- `flow`
- `invariant`
- `artifact`
- `impact`

## Node Rules

- Every note must have exactly one primary `node_kind`.
- Every note must have exactly one primary subject.
- A note must not mix `entity + flow`.
- A note must not mix `flow + release summary`.
- A note must not mix `baseline + implementation details`.
- A note must not mix `invariant + learning/reflection`.

## Category Map

- `00-baseline`
  - released runtime baseline
  - canonical closeout pointers
  - reconciliation state
- `01-runtime-entities`
  - supervisor
  - worker
  - planner
  - reactor
  - artifact bus
  - merge gate
  - recovery planner
  - worktree
- `02-execution-flows`
  - planner flow
  - worker execution flow
  - replay flow
  - merge flow
  - final gate flow
- `03-governance-invariants`
  - clean git tree
  - frozen base ref
  - isolated worktree
  - trusted artifacts only
  - deterministic failure codes
- `04-state-artifacts`
  - run state
  - worker state
  - artifact lineage
  - recovery decision
  - final gate
- `05-change-impact`
  - invalidation chains
  - boundary change propagation

## Exclusions

- Runtime logs are not ontology nodes.
- Benchmark dumps are not ontology nodes.
- Closeout copies are not ontology nodes.
- Code module trees are not ontology nodes by themselves.
