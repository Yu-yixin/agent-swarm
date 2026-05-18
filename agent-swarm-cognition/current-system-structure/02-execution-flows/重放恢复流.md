---
tags:
  - 执行流
---
# 重放恢复流

主对象：当前已发布运行时（released runtime）中的重放恢复流（Replay Recovery Flow）。

- `node_kind`: `flow`
- `status`: `current`

## 规范来源（Canonical Sources）

- [src/swarm_orchestrator/runtime/multi_worker.py](/mnt/c/Users/yuyix/Desktop/agent-swarm/src/swarm_orchestrator/runtime/multi_worker.py)
- [src/swarm_orchestrator/runtime/state/recovery_state.py](/mnt/c/Users/yuyix/Desktop/agent-swarm/src/swarm_orchestrator/runtime/state/recovery_state.py)
- [docs/runtime/failure_recovery_contract.md](/mnt/c/Users/yuyix/Desktop/agent-swarm/docs/runtime/failure_recovery_contract.md)
- [docs/runtime/replay_state_contract.md](/mnt/c/Users/yuyix/Desktop/agent-swarm/docs/runtime/replay_state_contract.md)

## 运行角色（Runtime Role）

这条执行流（flow）描述运行时如何从已持久化状态中决定“哪些工作者可以复用、哪些必须重跑、哪些下游必须阻断”，并把这个判断写成恢复决策（recovery decision）与重放执行轨迹（replay execution trace）。

## 读取内容（Reads）

- `run_state.yaml`
- `worker_state.yaml`
- `artifact_lineage.yaml`
- 依赖 DAG 与工作者声明产物
- 来源运行（source run）的冻结基线引用与受信任状态

## 写入内容（Writes）

- `recovery_decision.yaml`
- `replay_execution_trace.yaml`
- 更新后的 `worker_state.yaml`
- 更新后的 `run_state.yaml`

## 依赖项（Depends On）

- 恢复状态存储（recovery state store）
- 工件血缘（Artifact Lineage）中的受信任关系
- 依赖 DAG 的上游闭包（upstream closure）
- 工作者状态机（worker state machine）中的阻断与失效语义

## 不变量（Invariants）

- 只有受信任工件（trusted artifacts）才能进入重放复用（replay reuse）
- 上游失败会使下游进入阻断（blocked）或失效（invalidated）状态
- 重放决策（replay decision）必须基于持久化状态，而不是日志猜测
- 历史运行工件（historical run artifacts）不得在原地被修改

## 变更影响（Impact If Changed）

- 会改变重放边界（replay boundary）与失败恢复（failure recovery）的可信度
- 会改变哪些工作者状态可被视为可复用（reusable）
- 会影响合并闸门（merge gate）与最终闸门（final gate）对“本次运行实际执行了什么”的解释

## 未知项（Unknowns）

- 未来是否会引入更细粒度的“部分工件复用”策略，还是继续保持当前以工作者为主的重放决策粒度。
