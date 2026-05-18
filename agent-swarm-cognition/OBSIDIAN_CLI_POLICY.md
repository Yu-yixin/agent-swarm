---
tags:
  - 治理
  - 工具策略
aliases:
  - 笔记工具命令行策略
---
# 笔记工具命令行策略（Obsidian CLI 与 Skill Policy）

## 目的

本文件定义 `agent-swarm-cognition/` 中 Obsidian 相关 tooling 的允许范围与禁止范围。

## 允许项

- `read_note`
- `search_note`
- `create_note_from_template`
- `validate_metadata`
- `inspect_wikilinks`

## 禁止项

- bulk vault rewrite
- autonomous knowledge generation
- semantic memory
- ontology rewrite
- recursive reflection

## 当前可执行状态

基于当前工作环境检查：

- 未检测到 `obsidian` CLI 可执行文件
- 未检测到 `obsidian-cli` 可执行文件
- 官方可安装 skill 列表中未发现 `obsidian` 项
- `skill-installer` 安装目标是全局 `$CODEX_HOME/skills`

因此当前状态不是“正式启用官方 Obsidian skill”，而是：

- `agent-swarm/`：显式禁用 Obsidian skill 路径
- `agent-swarm-cognition/`：允许 Obsidian vault 作为认知导航载体，但不允许宣称已完成官方 workspace-local skill 安装

## 安装治理结论

在满足以下条件前，不执行官方 Obsidian skill 安装：

- 存在官方 `obsidian` skill
- 支持 workspace-local 安装
- 不污染 `agent-swarm/`
- 不污染全局 Codex 环境

## 约束

- Obsidian CLI 是 cognition tooling
- Obsidian CLI 不是 autonomous AI runtime
