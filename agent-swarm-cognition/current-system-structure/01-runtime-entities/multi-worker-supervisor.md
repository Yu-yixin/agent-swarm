# 多工作者监督器（Multi-Worker Supervisor）

主对象：当前已发布运行时（released runtime）中的 multi-worker supervisor。

- `node_kind`: `entity`
- `status`: `current`

## 规范来源（Canonical Sources）

- [src/swarm_orchestrator/runtime/multi_worker.py](/mnt/c/Users/yuyix/Desktop/agent-swarm/src/swarm_orchestrator/runtime/multi_worker.py)
- [docs/runtime/multi_worker_contract.md](/mnt/c/Users/yuyix/Desktop/agent-swarm/docs/runtime/multi_worker_contract.md)
- [docs/runtime/dependency_dag_contract.md](/mnt/c/Users/yuyix/Desktop/agent-swarm/docs/runtime/dependency_dag_contract.md)
- [docs/runtime/failure_recovery_contract.md](/mnt/c/Users/yuyix/Desktop/agent-swarm/docs/runtime/failure_recovery_contract.md)
- [docs/runtime/supervisor_digest_contract.md](/mnt/c/Users/yuyix/Desktop/agent-swarm/docs/runtime/supervisor_digest_contract.md)
- [docs/runtime/merge_gate_contract.md](/mnt/c/Users/yuyix/Desktop/agent-swarm/docs/runtime/merge_gate_contract.md)

## 运行角色（Runtime Role）

multi-worker supervisor 是当前已发布编排权威（released orchestration authority），负责 DAG 顺序执行、replay decision 持久化、reactor handoff、merge gate 生成以及 final gate 生成。

## 读取内容（Reads）

- worker specs 与 dependency declarations
- git 中的 frozen base ref
- replay requested 时的 source state
- worker validation reports 与 collected worker artifacts
- final gate 生成阶段使用的 reactor digest

## 写入内容（Writes）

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

## 依赖项（Depends On）

- dependency DAG validation
- artifact bus layout 与 ownership rules
- worker validation contract
- recovery planner
- reactor digest generation
- cleanup verification

## 不变量（Invariants）

- failed upstream dependency 之后不得继续运行 downstream workers
- trusted replay reuse 只能来自 persisted trusted state
- final gate 必须由 reactor digest 与 cleanup checks 共同生成
- 即使 worker success，cleanup failure 仍可让整个 run 失败

## 变更影响（Impact If Changed）

- 这里的变化会影响 worker scheduling、replay reuse、merge readiness 与 final gate semantics
- worker summary fields 的变化会传播到 recovery state、merge gate 与 supervisor result structure
- cleanup verification 的变化会直接传播到整个 run 的 pass/fail outcome

## 未知项（Unknowns）

- 较早的 [src/swarm_orchestrator/orchestrator.py](/mnt/c/Users/yuyix/Desktop/agent-swarm/src/swarm_orchestrator/orchestrator.py) foundation path 是否会长期与当前 released runtime supervisor path 并存。
