# Worker Validation To Final Gate

Primary subject: the current flow from validated worker output to `final_gate.yaml`.

- `node_kind`: `flow`
- `status`: `current`

## Canonical Sources

- [src/swarm_orchestrator/runtime/result_validation.py](/mnt/c/Users/yuyix/Desktop/agent-swarm/src/swarm_orchestrator/runtime/result_validation.py)
- [src/swarm_orchestrator/reactor/digest.py](/mnt/c/Users/yuyix/Desktop/agent-swarm/src/swarm_orchestrator/reactor/digest.py)
- [src/swarm_orchestrator/runtime/merge_gate.py](/mnt/c/Users/yuyix/Desktop/agent-swarm/src/swarm_orchestrator/runtime/merge_gate.py)
- [src/swarm_orchestrator/runtime/supervisor_digest_gate.py](/mnt/c/Users/yuyix/Desktop/agent-swarm/src/swarm_orchestrator/runtime/supervisor_digest_gate.py)
- [docs/runtime/runtime_contract.md](/mnt/c/Users/yuyix/Desktop/agent-swarm/docs/runtime/runtime_contract.md)
- [docs/runtime/reactor_contract.md](/mnt/c/Users/yuyix/Desktop/agent-swarm/docs/runtime/reactor_contract.md)
- [docs/runtime/supervisor_digest_contract.md](/mnt/c/Users/yuyix/Desktop/agent-swarm/docs/runtime/supervisor_digest_contract.md)
- [docs/runtime/merge_gate_contract.md](/mnt/c/Users/yuyix/Desktop/agent-swarm/docs/runtime/merge_gate_contract.md)

## Runtime Role

This flow turns per-worker validated runtime outputs into reactor summary, merge readiness evidence, and the final pass/fail gate for the run.

## Reads

- `worker-result.json`
- `agent_result.yaml`
- `verification.yaml`
- `metrics.yaml`
- `dag_execution_trace.yaml`
- frozen base ref and current base ref
- cleanup verification state

## Writes

- trusted or untrusted worker validation outcome
- `supervisor_digest.yaml`
- `merge_gate.yaml`
- `auto_merge_result.yaml`
- `final_gate.yaml`

## Depends On

- worker runtime contract producing valid artifacts
- artifact bus collecting required worker files
- reactor reading worker-owned artifacts without mutating them
- merge gate using persisted runtime state only
- final gate consuming reactor digest plus cleanup checks

## Invariants

- worker success is not inferred from stdout alone
- missing or invalid worker artifacts block trusted promotion
- merge readiness is evaluated after cleanup verification
- final gate must fail deterministically when digest or requested auto-merge state is invalid

## Impact If Changed

- worker validation
- artifact trust
- reactor digest
- merge readiness
- final gate

## Unknowns

- Whether a future runtime release will keep merge gate and final gate as separate persisted artifacts instead of collapsing them into one gate file.
