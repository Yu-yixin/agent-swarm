---
tags:
  - 运行时实体
---
# 工件总线

主对象：当前已发布运行时（released runtime）中的工件总线（Artifact Bus）。

- `node_kind`: `entity`
- `status`: `current`

## 规范来源（Canonical Sources）

- [src/swarm_orchestrator/runtime/artifact_bus.py](/mnt/c/Users/yuyix/Desktop/agent-swarm/src/swarm_orchestrator/runtime/artifact_bus.py)
- [docs/runtime/artifact_bus_contract.md](/mnt/c/Users/yuyix/Desktop/agent-swarm/docs/runtime/artifact_bus_contract.md)
- [docs/runtime/failure_recovery_contract.md](/mnt/c/Users/yuyix/Desktop/agent-swarm/docs/runtime/failure_recovery_contract.md)

## 运行角色（Runtime Role）

工件总线（Artifact Bus）是运行时工件传输层（artifact transport layer），负责准备 `.artifacts/<run_id>/` 布局、收集工作者工件（worker artifacts）、为依赖工作者暂存只读输入，以及维护“谁可以写哪里”的所有权边界。

## 读取内容（Reads）

- 工作者产出的 `artifacts/` 目录
- 工作者声明的产物标识（artifact ids）与依赖声明（dependency declarations）
- 重放与恢复阶段需要的既有工件路径
- `.artifacts/<run_id>/workers/<worker_id>/` 下的受控布局

## 写入内容（Writes）

- `.artifacts/<run_id>/workers/<worker_id>/` 下的收集工件
- `.artifacts/<run_id>/reactor/supervisor_digest.yaml`
- `.artifacts/<run_id>/supervisor/final_gate.yaml`
- 下游工作者的只读依赖输入目录（dependency input directory）

## 依赖项（Depends On）

- 工件总线契约（artifact bus contract）中的目录所有权规则
- 工作者状态（worker state）中的已声明产物信息
- 路径安全检查（path safety checks）与目标冲突检查（target conflict checks）
- 失败恢复契约（failure recovery contract）中的受信任工件复用规则

## 不变量（Invariants）

- 工作者只能写入自己的工作者目录（worker-owned directory）
- 反应器（reactor）与监督器（supervisor）不得回写工作者拥有的工件
- 下游依赖输入必须是只读暂存，不得成为新的长期真相来源
- 工件总线（Artifact Bus）不是记忆层（memory layer）或语义存储层（semantic storage layer）

## 变更影响（Impact If Changed）

- 会影响依赖输入装配（dependency input staging）与跨工作者工件消费
- 会影响受信任工件复用（trusted artifact reuse）与重放边界
- 会影响反应器摘要（reactor digest）和最终闸门（final gate）的输入完整性

## 未知项（Unknowns）

- 未来发布是否会把更多监督器级工件（supervisor-level artifacts）迁入 `.artifacts/<run_id>/supervisor/`，还是继续分散在现有目录结构中。
