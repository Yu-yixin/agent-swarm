# 工作者校验到最终闸门（Worker Validation To Final Gate）

主对象：从已校验的工作者输出（validated worker output）到 `final_gate.yaml` 的当前执行流。

- `node_kind`: `flow`
- `status`: `current`

## 规范来源（Canonical Sources）

- [src/swarm_orchestrator/runtime/result_validation.py](/mnt/c/Users/yuyix/Desktop/agent-swarm/src/swarm_orchestrator/runtime/result_validation.py)
- [src/swarm_orchestrator/reactor/digest.py](/mnt/c/Users/yuyix/Desktop/agent-swarm/src/swarm_orchestrator/reactor/digest.py)
- [src/swarm_orchestrator/runtime/merge_gate.py](/mnt/c/Users/yuyix/Desktop/agent-swarm/src/swarm_orchestrator/runtime/merge_gate.py)
- [src/swarm_orchestrator/runtime/supervisor_digest_gate.py](/mnt/c/Users/yuyix/Desktop/agent-swarm/src/swarm_orchestrator/runtime/supervisor_digest_gate.py)
- [docs/runtime/runtime_contract.md](/mnt/c/Users/yuyix/Desktop/agent-swarm/docs/runtime/runtime_contract.md)
- [docs/runtime/reactor_contract.md](/mnt/c/Users/yuyix/Desktop/agent-swarm/docs/runtime/reactor_contract.md)
- [docs/runtime/supervisor_digest_contract.md](/mnt/c/Users/yuyix/Desktop/agent-swarm/docs/runtime/supervisor_digest_contract.md)
- [docs/runtime/merge_gate_contract.md](/mnt/c/Users/yuyix/Desktop/agent-swarm/docs/runtime/merge_gate_contract.md)

## 运行角色（Runtime Role）

这条执行流（flow）负责把每个 worker 的 validated runtime outputs 转换成 reactor summary、merge readiness evidence，以及整个 run 的 final pass/fail gate。

## 读取内容（Reads）

- `worker-result.json`
- `agent_result.yaml`
- `verification.yaml`
- `metrics.yaml`
- `dag_execution_trace.yaml`
- frozen base ref 与 current base ref
- cleanup verification state

## 写入内容（Writes）

- trusted 或 untrusted 的 worker validation outcome
- `supervisor_digest.yaml`
- `merge_gate.yaml`
- `auto_merge_result.yaml`
- `final_gate.yaml`

## 依赖项（Depends On）

- worker runtime contract 产生有效 artifacts
- artifact bus 正确收集 required worker files
- reactor 只读 worker-owned artifacts，且不修改它们
- merge gate 只依赖 persisted runtime state
- final gate 只消费 reactor digest 与 cleanup checks

## 不变量（Invariants）

- worker success 不得从 stdout 单独推断
- missing 或 invalid worker artifacts 必须阻断 trusted promotion
- merge readiness 必须在 cleanup verification 之后评估
- 当 digest 或 requested auto-merge state 无效时，final gate 必须确定性失败

## 变更影响（Impact If Changed）

- worker validation
- artifact trust
- reactor digest
- merge readiness
- final gate

## 未知项（Unknowns）

- 未来 runtime release 是否仍会把 merge gate 与 final gate 保持为两个独立的 persisted artifacts，而不是收敛成单一 gate file。
