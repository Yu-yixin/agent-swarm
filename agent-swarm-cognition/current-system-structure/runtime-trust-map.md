---
tags:
  - 导航
  - 失效链
---
# 运行时信任地图

主对象：当前已发布运行时（released runtime）中的受信任传播导航入口。

- `node_kind`: `impact`
- `status`: `current`

## 规范来源（Canonical Sources）

- [src/swarm_orchestrator/runtime/multi_worker.py](/mnt/c/Users/yuyix/Desktop/agent-swarm/src/swarm_orchestrator/runtime/multi_worker.py)
- [src/swarm_orchestrator/runtime/result_validation.py](/mnt/c/Users/yuyix/Desktop/agent-swarm/src/swarm_orchestrator/runtime/result_validation.py)
- [src/swarm_orchestrator/runtime/merge_gate.py](/mnt/c/Users/yuyix/Desktop/agent-swarm/src/swarm_orchestrator/runtime/merge_gate.py)
- [docs/runtime/failure_recovery_contract.md](/mnt/c/Users/yuyix/Desktop/agent-swarm/docs/runtime/failure_recovery_contract.md)
- [docs/runtime/merge_gate_contract.md](/mnt/c/Users/yuyix/Desktop/agent-swarm/docs/runtime/merge_gate_contract.md)

## 运行角色（Runtime Role）

运行时信任地图（runtime trust map）是手工维护的确定性导航层（deterministic navigation layer），用于把多工作者执行、工作者校验、工件血缘、合并闸门与最终闸门串成一条可追踪的受信任传播路径，而不是复制这些节点各自的实现细节。

## 读取内容（Reads）

- [多工作者执行流](/mnt/c/Users/yuyix/Desktop/agent-swarm/agent-swarm-cognition/current-system-structure/02-execution-flows/multi-worker-execution-flow.md)
- [工作者校验到最终闸门](/mnt/c/Users/yuyix/Desktop/agent-swarm/agent-swarm-cognition/current-system-structure/02-execution-flows/worker-validation-to-final-gate.md)
- [工件血缘](/mnt/c/Users/yuyix/Desktop/agent-swarm/agent-swarm-cognition/current-system-structure/04-state-artifacts/artifact-lineage.md)
- [合并闸门](/mnt/c/Users/yuyix/Desktop/agent-swarm/agent-swarm-cognition/current-system-structure/01-runtime-entities/merge-gate.md)
- [当前运行时基线](/mnt/c/Users/yuyix/Desktop/agent-swarm/agent-swarm-cognition/current-system-structure/00-baseline/current-runtime-baseline.md)

## 写入内容（Writes）

- 不向 runtime repository 写入任何内容
- 仅作为人工维护的导航索引，组织 trust path 入口

## 依赖项（Depends On）

- 多工作者监督器（Multi-Worker Supervisor）的执行阶段
- 工作者校验（worker validation）与工件信任提升
- 工件血缘（Artifact Lineage）的可追溯性
- 合并闸门（Merge Gate）与最终闸门（final gate）判定

## 不变量（Invariants）

- 地图顺序必须保持确定性，不依赖自动语义推断
- 地图只索引现有节点，不复制长篇运行时 prose
- 英文术语只能作为正文映射，不得回到标题层

## 变更影响（Impact If Changed）

- 如果信任传播顺序变化，必须同时复查执行流、状态工件与失效链索引
- 如果合并闸门（merge gate）或最终闸门（final gate）边界变化，当前导航入口会失真

## 未知项（Unknowns）

- 未来是否需要把“工作者校验之前的输入信任”单独抽成新的导航入口，而不是继续并入当前地图。

## 导航路径

1. [多工作者执行流](/mnt/c/Users/yuyix/Desktop/agent-swarm/agent-swarm-cognition/current-system-structure/02-execution-flows/multi-worker-execution-flow.md)
2. [工作者校验到最终闸门](/mnt/c/Users/yuyix/Desktop/agent-swarm/agent-swarm-cognition/current-system-structure/02-execution-flows/worker-validation-to-final-gate.md)
3. [工件血缘](/mnt/c/Users/yuyix/Desktop/agent-swarm/agent-swarm-cognition/current-system-structure/04-state-artifacts/artifact-lineage.md)
4. [合并闸门](/mnt/c/Users/yuyix/Desktop/agent-swarm/agent-swarm-cognition/current-system-structure/01-runtime-entities/merge-gate.md)
5. `final_gate.yaml`
