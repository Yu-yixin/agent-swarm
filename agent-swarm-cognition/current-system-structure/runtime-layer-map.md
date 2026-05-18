---
tags:
  - 导航
  - 基础层
---
# 运行时层级地图

主对象：当前系统结构中的 released runtime、foundation layer 与 governance layer 的边界导航。

- `node_kind`: `impact`
- `status`: `current`

## 规范来源（Canonical Sources）

- [README.md](/mnt/c/Users/yuyix/Desktop/agent-swarm/README.md)
- [GOVERNANCE.md](/mnt/c/Users/yuyix/Desktop/agent-swarm/GOVERNANCE.md)
- [src/swarm_orchestrator/runtime/multi_worker.py](/mnt/c/Users/yuyix/Desktop/agent-swarm/src/swarm_orchestrator/runtime/multi_worker.py)
- [src/swarm_orchestrator/worktree.py](/mnt/c/Users/yuyix/Desktop/agent-swarm/src/swarm_orchestrator/worktree.py)
- [docs/runtime/merge_gate_contract.md](/mnt/c/Users/yuyix/Desktop/agent-swarm/docs/runtime/merge_gate_contract.md)

## 运行角色（Runtime Role）

运行时层级地图（runtime layer map）用于区分当前已发布运行时（released runtime）、基础层（foundation layer）与治理层（governance layer），防止 review 或未来扩展时把 status 不同的节点混成同一层真相。

## 读取内容（Reads）

- [当前运行时基线](/mnt/c/Users/yuyix/Desktop/agent-swarm/agent-swarm-cognition/current-system-structure/00-baseline/current-runtime-baseline.md)
- [多工作者监督器](/mnt/c/Users/yuyix/Desktop/agent-swarm/agent-swarm-cognition/current-system-structure/01-runtime-entities/multi-worker-supervisor.md)
- [工作树管理器](/mnt/c/Users/yuyix/Desktop/agent-swarm/agent-swarm-cognition/current-system-structure/01-runtime-entities/worktree-manager.md)
- [干净仓库状态不变量](/mnt/c/Users/yuyix/Desktop/agent-swarm/agent-swarm-cognition/current-system-structure/03-governance-invariants/clean-git-tree-invariant.md)
- [冻结基线引用不变量](/mnt/c/Users/yuyix/Desktop/agent-swarm/agent-swarm-cognition/current-system-structure/03-governance-invariants/frozen-base-ref-invariant.md)

## 写入内容（Writes）

- 不向 runtime repository 写入任何内容
- 仅给出手工维护的层级导航分组

## 依赖项（Depends On）

- baseline 状态分类
- `current` 与 `foundation` 的严格分离
- 治理不变量（governance invariants）对 released runtime 的覆盖关系

## 不变量（Invariants）

- `foundation` 节点不得在地图中冒充 `current`
- 治理层（governance layer）解释的是约束，不是新的运行时实体
- 导航层必须先分层，再链接具体节点

## 变更影响（Impact If Changed）

- 若层级边界失真，会直接导致 ontology overlap 与 truth drift
- 若 released runtime 主路径发生变化，这张地图需要先于普通索引更新

## 未知项（Unknowns）

- 未来是否需要把“状态工件层”单独提升为第四个常驻导航层，而不是继续挂在 released runtime 下说明。

## 层级分组

### 当前已发布运行时

- [当前运行时基线](/mnt/c/Users/yuyix/Desktop/agent-swarm/agent-swarm-cognition/current-system-structure/00-baseline/current-runtime-baseline.md)
- [多工作者监督器](/mnt/c/Users/yuyix/Desktop/agent-swarm/agent-swarm-cognition/current-system-structure/01-runtime-entities/multi-worker-supervisor.md)
- [多工作者执行流](/mnt/c/Users/yuyix/Desktop/agent-swarm/agent-swarm-cognition/current-system-structure/02-execution-flows/multi-worker-execution-flow.md)
- [合并闸门](/mnt/c/Users/yuyix/Desktop/agent-swarm/agent-swarm-cognition/current-system-structure/01-runtime-entities/merge-gate.md)

### 基础层

- [工作树管理器](/mnt/c/Users/yuyix/Desktop/agent-swarm/agent-swarm-cognition/current-system-structure/01-runtime-entities/worktree-manager.md)

### 治理层

- [干净仓库状态不变量](/mnt/c/Users/yuyix/Desktop/agent-swarm/agent-swarm-cognition/current-system-structure/03-governance-invariants/clean-git-tree-invariant.md)
- [冻结基线引用不变量](/mnt/c/Users/yuyix/Desktop/agent-swarm/agent-swarm-cognition/current-system-structure/03-governance-invariants/frozen-base-ref-invariant.md)
