---
tags:
  - 本体结构
aliases:
  - 本体结构
---
# 本体结构

## 范围

- 当前阶段只映射 `current-system-structure/`
- 当前阶段不建设 `knowledge/`、`learning/`、`reflection/`、semantic memory 或 autonomous note generation
- 本体结构必须同时以仓库真相（repository truth）与运行时真相（runtime truth）为基础

## 允许的节点类型

- `baseline`
- `entity`
- `flow`
- `invariant`
- `artifact`
- `impact`

## 节点规则

- 每篇笔记（note）必须且只能有一个 primary `node_kind`
- 每篇笔记（note）必须且只能有一个 primary subject
- note 不得混合 `entity + flow`
- note 不得混合 `flow + release summary`
- note 不得混合 `baseline + implementation details`
- note 不得混合 `invariant + learning/reflection`

## 分类结构

- `00-baseline`
- 当前发布的运行时基线（released runtime baseline）
- canonical closeout pointer
- reconciliation state
- `01-runtime-entities`
  - supervisor
  - worker
  - planner
  - reactor
  - artifact bus
  - merge gate
  - recovery planner
  - worktree
- `02-execution-flows`
  - planner flow
  - worker execution flow
  - replay flow
  - merge flow
  - final gate flow
- `03-governance-invariants`
  - clean git tree
  - frozen base ref
  - isolated worktree
  - trusted artifacts only
  - deterministic failure codes
- `04-state-artifacts`
  - run state
  - worker state
  - artifact lineage
  - recovery decision
  - final gate
- `05-change-impact`
- 失效链（invalidation chain）
- 边界变更传播（boundary change propagation）

## 导航层说明

- 导航层（navigation layer）用于人工维护的确定性入口
- 导航层不是自动语义图（semantic graph）
- 导航层不得新增新的 ontology category
- 导航层只索引已有节点与已有关系，不复制运行时长篇描述

## 排除项

- 运行时日志（runtime logs）不是 ontology node
- 基准转储（benchmark dumps）不是 ontology node
- closeout 副本（closeout copies）不是 ontology node
- 代码模块目录树本身不是 ontology
