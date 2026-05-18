---
tags:
  - 运行时实体
  - 基础层
---
# 工作树管理器

主对象：基础层（foundation）中的工作树管理器（Worktree Manager）。

- `node_kind`: `entity`
- `status`: `foundation`

## 规范来源（Canonical Sources）

- [src/swarm_orchestrator/worktree.py](/mnt/c/Users/yuyix/Desktop/agent-swarm/src/swarm_orchestrator/worktree.py)
- [docs/runtime/container_path_mapping.md](/mnt/c/Users/yuyix/Desktop/agent-swarm/docs/runtime/container_path_mapping.md)
- [GOVERNANCE.md](/mnt/c/Users/yuyix/Desktop/agent-swarm/GOVERNANCE.md)

## 运行角色（Runtime Role）

工作树管理器（Worktree Manager）代表较早编排基础层（orchestration foundation）中的工作树隔离能力，负责准备分支化工作树（branched worktree）、校验仓库可用性，以及在清理阶段回收工作树与临时分支。它不是当前 released runtime 的主编排权威，但仍定义了重要的隔离边界。

## 读取内容（Reads）

- 仓库根目录中的 Git 状态
- 基线分支（base branch）是否存在
- 目标工作树路径与任务标识（task id）
- 容器路径映射（container path mapping）相关约束

## 写入内容（Writes）

- `.agent-worktrees/` 或指定工作树根目录下的工作树
- `swarm/<run_id>/<task_id>` 形式的临时分支
- 清理阶段的工作树移除与分支删除结果

## 依赖项（Depends On）

- 干净 Git 状态不变量（Clean Git Tree Invariant）
- 基线分支存在性与可解析性
- 工作树路径命名规则（worktree naming rules）
- 容器中 `.git` 指针重写与恢复机制

## 不变量（Invariants）

- 在未显式允许脏工作区（dirty worktree）时，工作树准备必须要求仓库干净
- 每个工作树必须绑定到单一临时分支（temporary branch）
- 清理阶段不得遗留孤立分支（orphaned branch）或未移除工作树
- 该实体属于基础层（foundation），不得被误写成当前 released runtime 的完整执行权威

## 变更影响（Impact If Changed）

- 会影响工作树隔离（worktree isolation）与任务级分支生命周期
- 会影响容器运行时中的 Git 指针可用性
- 会影响对较早编排路径（foundation orchestration path）的历史理解与边界说明

## 未知项（Unknowns）

- 当前 released runtime 是否会继续保留独立的 `WorktreeManager` 抽象，还是逐步把工作树职责完全内嵌到新的工作者运行时准备流程中。
