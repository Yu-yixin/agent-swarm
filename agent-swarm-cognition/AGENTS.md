---
tags:
  - 治理
  - 协作代理
aliases:
  - 协作代理说明
---
# 协作代理说明

## 角色边界

本工作区只用于：

- current system structure mapping
- ontology
- change impact tracing
- Obsidian 导航辅助

本工作区不用于：

- runtime code changes
- merge operations
- benchmark execution
- planner/runtime implementation changes
- semantic memory
- autonomous note generation

## 工作区隔离

- 当前工作目录位于 `agent-swarm-cognition/` 时，允许进行 cognition 层任务。
- 如果任务需要修改 `agent-swarm/` runtime 代码，必须停止并拆分为独立 session。
- 不允许在 cognition session 中直接承担 runtime implementation 任务。

## 工具规则（Obsidian）

Obsidian tooling 只允许用于：

- vault navigation
- note creation
- metadata validation
- wikilink validation

Obsidian tooling 禁止用于：

- runtime code changes
- merge operations
- benchmark execution
- planner/runtime changes
- ontology auto-generation
- recursive reflection
- semantic memory

## 当前环境事实

- 当前 Codex 环境未检测到本地 `obsidian` 或 `obsidian-cli` 可执行文件。
- 当前官方可安装 skills 列表中未发现 `obsidian` skill。
- 当前 `skill-installer` 默认安装位置为全局 `$CODEX_HOME/skills`，不满足“仅在 cognition workspace 生效”的隔离要求。

因此：

- 不得在 `agent-swarm/` runtime workspace 中启用或模拟 Obsidian skill。
- 在 `agent-swarm-cognition/` 中，只能采用显式治理规则与本地 vault 约束，不得声称已完成官方 workspace-local skill 安装。

## 中文优先

- 所有 Obsidian 输出默认使用中文。
- 保留必要英文工程术语用于精确映射。
- 不允许纯英文系统地图笔记。

## 冲突处理

如果出现 mixed task：

1. 先拆分 cognition task 与 runtime task
2. 在 `agent-swarm-cognition/` 完成结构映射
3. 在独立 runtime session 中处理代码工作
