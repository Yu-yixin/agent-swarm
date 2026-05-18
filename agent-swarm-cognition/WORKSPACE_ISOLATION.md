# Workspace Isolation

## 目标

确保 `agent-swarm` 与 `agent-swarm-cognition` 的职责彻底分离。

## Runtime Workspace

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

## Cognition Workspace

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

## Mixed Tasks

如任务同时包含 cognition 与 runtime：

- 不在同一 session 中混做
- 先拆成两个任务面
- cognition task 在 `agent-swarm-cognition/`
- runtime task 在 `agent-swarm/`

## Boundary Rule

- cognition layer 是 derived system map
- runtime repo 仍然是唯一 source of truth
- cognition 文件不得反向驱动 runtime 行为

