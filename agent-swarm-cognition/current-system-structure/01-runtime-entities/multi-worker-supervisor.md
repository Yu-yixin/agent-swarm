# Multi-Worker Supervisor

Primary subject: the current multi-worker runtime supervisor.

- `node_kind`: `entity`
- `status`: `current`

## Canonical Sources

- [src/swarm_orchestrator/runtime/multi_worker.py](/mnt/c/Users/yuyix/Desktop/agent-swarm/src/swarm_orchestrator/runtime/multi_worker.py)
- [docs/runtime/multi_worker_contract.md](/mnt/c/Users/yuyix/Desktop/agent-swarm/docs/runtime/multi_worker_contract.md)
- [docs/runtime/dependency_dag_contract.md](/mnt/c/Users/yuyix/Desktop/agent-swarm/docs/runtime/dependency_dag_contract.md)
- [docs/runtime/failure_recovery_contract.md](/mnt/c/Users/yuyix/Desktop/agent-swarm/docs/runtime/failure_recovery_contract.md)
- [docs/runtime/supervisor_digest_contract.md](/mnt/c/Users/yuyix/Desktop/agent-swarm/docs/runtime/supervisor_digest_contract.md)
- [docs/runtime/merge_gate_contract.md](/mnt/c/Users/yuyix/Desktop/agent-swarm/docs/runtime/merge_gate_contract.md)

## Runtime Role

The multi-worker supervisor is the released orchestration authority for DAG-ordered worker execution, replay decision persistence, reactor handoff, merge gate generation, and final gate generation.

## Reads

- worker specs and dependency declarations
- frozen base ref from git
- replay source state when replay is requested
- worker validation reports and collected worker artifacts
- reactor digest during final gate generation

## Writes

- `dag_execution_trace.yaml`
- `run_state.yaml`
- `worker_state.yaml`
- `artifact_lineage.yaml`
- `recovery_decision.yaml`
- `replay_execution_trace.yaml`
- `merge_gate.yaml`
- `auto_merge_result.yaml`
- `final_gate.yaml`
- `supervisor-result.json`

## Depends On

- dependency DAG validation
- artifact bus layout and ownership rules
- worker validation contract
- recovery planner
- reactor digest generation
- cleanup verification

## Invariants

- downstream workers do not run after failed upstream dependencies
- trusted replay reuse comes only from persisted trusted state
- final gate is generated from reactor digest plus cleanup checks
- cleanup failure can fail the overall run even after worker success

## Impact If Changed

- changes here affect worker scheduling, replay reuse, merge readiness, and final gate semantics
- changes to worker summary fields propagate into recovery state, merge gate, and supervisor result structure
- changes to cleanup verification propagate directly into pass/fail outcomes for the full run

## Unknowns

- Whether the older [src/swarm_orchestrator/orchestrator.py](/mnt/c/Users/yuyix/Desktop/agent-swarm/src/swarm_orchestrator/orchestrator.py) foundation path will remain long-term alongside the released runtime supervisor path.
