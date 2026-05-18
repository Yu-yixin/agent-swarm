# 冻结基线引用不变量（Frozen Base Ref Invariant）

主对象：运行时治理中的冻结基线引用不变量（Frozen Base Ref Invariant）。

- `node_kind`: `invariant`
- `status`: `current`

## 规范来源（Canonical Sources）

- [src/swarm_orchestrator/runtime/multi_worker.py](/mnt/c/Users/yuyix/Desktop/agent-swarm/src/swarm_orchestrator/runtime/multi_worker.py)
- [src/swarm_orchestrator/runtime/state/recovery_state.py](/mnt/c/Users/yuyix/Desktop/agent-swarm/src/swarm_orchestrator/runtime/state/recovery_state.py)
- [src/swarm_orchestrator/runtime/merge_gate.py](/mnt/c/Users/yuyix/Desktop/agent-swarm/src/swarm_orchestrator/runtime/merge_gate.py)
- [docs/runtime/merge_gate_contract.md](/mnt/c/Users/yuyix/Desktop/agent-swarm/docs/runtime/merge_gate_contract.md)
- [docs/runtime/failure_recovery_contract.md](/mnt/c/Users/yuyix/Desktop/agent-swarm/docs/runtime/failure_recovery_contract.md)

## 运行角色（Runtime Role）

冻结基线引用不变量（Frozen Base Ref Invariant）把一次运行（run）的代码基线固定在启动时解析出的单一引用上，用来约束多工作者执行、失败恢复和自动合并都围绕同一基线真相工作。

## 读取内容（Reads）

- 运行开始时解析出的基线引用
- `run_state.yaml` 中持久化的 `frozen_base_ref`
- 自动合并前的当前基线引用
- 恢复与重放阶段的来源运行基线信息

## 写入内容（Writes）

- `run_state.yaml` 中的 `frozen_base_ref`
- 与基线漂移相关的阻断或失败结果

## 依赖项（Depends On）

- Git 引用解析
- 多工作者监督器（Multi-Worker Supervisor）启动流程
- 合并闸门（Merge Gate）中的基线一致性检查
- 重放恢复流（Replay Recovery Flow）中的来源运行比较

## 不变量（Invariants）

- 一次运行的所有工作者必须共享同一冻结基线引用（frozen base ref）
- 自动合并（auto-merge）不得跨越基线漂移（base drift）
- 重放复用（replay reuse）不得把不同基线下的状态误当成同一真相

## 变更影响（Impact If Changed）

- 会影响受信任复用（trusted reuse）的合法边界
- 会影响合并闸门（merge gate）与最终闸门（final gate）的可信度
- 会改变失败恢复（failure recovery）对来源运行（source run）的匹配规则

## 未知项（Unknowns）

- 未来是否会允许更显式的“跨基线恢复”模式，并通过新的治理字段进行隔离，而不是直接阻断。
