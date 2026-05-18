---
tags:
  - 导航
  - 失效链
---
# 失效链索引

主对象：当前已发布运行时（released runtime）中的失效传播导航入口。

- `node_kind`: `impact`
- `status`: `current`

## 规范来源（Canonical Sources）

- [src/swarm_orchestrator/runtime/multi_worker.py](/mnt/c/Users/yuyix/Desktop/agent-swarm/src/swarm_orchestrator/runtime/multi_worker.py)
- [src/swarm_orchestrator/runtime/state/recovery_state.py](/mnt/c/Users/yuyix/Desktop/agent-swarm/src/swarm_orchestrator/runtime/state/recovery_state.py)
- [src/swarm_orchestrator/runtime/merge_gate.py](/mnt/c/Users/yuyix/Desktop/agent-swarm/src/swarm_orchestrator/runtime/merge_gate.py)
- [docs/runtime/failure_recovery_contract.md](/mnt/c/Users/yuyix/Desktop/agent-swarm/docs/runtime/failure_recovery_contract.md)
- [docs/runtime/replay_state_contract.md](/mnt/c/Users/yuyix/Desktop/agent-swarm/docs/runtime/replay_state_contract.md)

## 运行角色（Runtime Role）

失效链索引（invalidation chain index）把当前系统里最关键的 3 条失效传播路径收束成稳定入口，方便从单点失败回看下游影响，而不把相同关系重复写进多个 note。

## 读取内容（Reads）

- [工作者校验到最终闸门失效链](/mnt/c/Users/yuyix/Desktop/agent-swarm/agent-swarm-cognition/current-system-structure/05-change-impact/worker-validation-to-final-gate-invalidation-chain.md)
- [重放恢复流](/mnt/c/Users/yuyix/Desktop/agent-swarm/agent-swarm-cognition/current-system-structure/02-execution-flows/replay-recovery-flow.md)
- [冻结基线引用不变量](/mnt/c/Users/yuyix/Desktop/agent-swarm/agent-swarm-cognition/current-system-structure/03-governance-invariants/frozen-base-ref-invariant.md)
- [当前运行时基线](/mnt/c/Users/yuyix/Desktop/agent-swarm/agent-swarm-cognition/current-system-structure/00-baseline/current-runtime-baseline.md)

## 写入内容（Writes）

- 不向 runtime repository 写入任何内容
- 仅写出人工维护的索引顺序与入口分组

## 依赖项（Depends On）

- 工作者校验（worker validation）与受信任提升规则
- 重放恢复流（Replay Recovery Flow）中的阻断与失效语义
- 冻结基线引用不变量（Frozen Base Ref Invariant）与基线状态分类

## 不变量（Invariants）

- 每条索引链必须指向唯一主 note，不得复制原链条解释
- 基线失效链必须区分 current、historical、superseded 与 foundation
- 导航层不能把 replay 失效与 validation 失效混成同一条主链

## 变更影响（Impact If Changed）

- 若这里的入口划分失真，review 时会更难判断 failure propagation 的覆盖范围
- 若链条主 note 发生重命名或迁移，这个索引必须同步更新

## 未知项（Unknowns）

- 未来是否需要单独为自动合并失败建立一条独立失效链入口。

## 索引入口

### 工作者校验链

- [工作者校验到最终闸门失效链](/mnt/c/Users/yuyix/Desktop/agent-swarm/agent-swarm-cognition/current-system-structure/05-change-impact/worker-validation-to-final-gate-invalidation-chain.md)

### 重放恢复链

- [重放恢复流](/mnt/c/Users/yuyix/Desktop/agent-swarm/agent-swarm-cognition/current-system-structure/02-execution-flows/replay-recovery-flow.md)
- [工件血缘](/mnt/c/Users/yuyix/Desktop/agent-swarm/agent-swarm-cognition/current-system-structure/04-state-artifacts/artifact-lineage.md)
- [运行状态](/mnt/c/Users/yuyix/Desktop/agent-swarm/agent-swarm-cognition/current-system-structure/04-state-artifacts/run-state.md)

### 基线失效链

- [当前运行时基线](/mnt/c/Users/yuyix/Desktop/agent-swarm/agent-swarm-cognition/current-system-structure/00-baseline/current-runtime-baseline.md)
- [冻结基线引用不变量](/mnt/c/Users/yuyix/Desktop/agent-swarm/agent-swarm-cognition/current-system-structure/03-governance-invariants/frozen-base-ref-invariant.md)
- [合并闸门](/mnt/c/Users/yuyix/Desktop/agent-swarm/agent-swarm-cognition/current-system-structure/01-runtime-entities/merge-gate.md)
