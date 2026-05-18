---
tags:
  - 治理
  - 工作区隔离
aliases:
  - 工作区隔离
---
# 工作区隔离

## 目标

确保 `agent-swarm` 与 `agent-swarm-cognition` 的职责彻底分离。

## 运行时工作区

路径：

- `agent-swarm/`

用途：

- runtime implementation
- orchestration
- validation
- release engineering

禁止：

- obsidian skills
- cognition templates
- vault metadata

## 认知工作区

路径：

- `agent-swarm-cognition/`

用途：

- current system structure mapping
- ontology
- impact tracking
- obsidian navigation

允许：

- vault navigation
- note creation
- metadata validation
- wikilink validation

## 混合任务

如任务同时包含 cognition 与 runtime：

- 不在同一 session 中混做
- 先拆成两个任务面
- cognition task 在 `agent-swarm-cognition/`
- runtime task 在 `agent-swarm/`

## 边界规则

- cognition layer 是 derived system map
- runtime repo 仍然是唯一 source of truth
- cognition 文件不得反向驱动 runtime 行为
