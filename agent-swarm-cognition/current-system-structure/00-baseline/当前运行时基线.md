---
tags:
  - 当前基线
---
# 当前运行时基线

主对象：`agent-swarm` 当前发布的运行时基线（released runtime baseline）。

- `node_kind`: `baseline`
- `status`: `current`

## 规范来源（Canonical Sources）

- [README.md](/mnt/c/Users/yuyix/Desktop/agent-swarm/README.md)
- [reports/runtime/parallel_execution_v1_release_closeout.md](/mnt/c/Users/yuyix/Desktop/agent-swarm/reports/runtime/parallel_execution_v1_release_closeout.md)
- [reports/runtime/runtime_release_index.yaml](/mnt/c/Users/yuyix/Desktop/agent-swarm/reports/runtime/runtime_release_index.yaml)
- [reports/runtime/parallel_execution_release_reconciliation.md](/mnt/c/Users/yuyix/Desktop/agent-swarm/reports/runtime/parallel_execution_release_reconciliation.md)

## 运行角色（Runtime Role）

当前运行时基线（Current Runtime Baseline）note 用来标识哪个运行时发布版本（runtime release）是当前 truth，以及哪些 release documents 属于 historical、superseded 或 foundation 层。

## 读取内容（Reads）

- [README.md](/mnt/c/Users/yuyix/Desktop/agent-swarm/README.md) 中声明的发布状态（release status）
- [reports/runtime/parallel_execution_v1_release_closeout.md](/mnt/c/Users/yuyix/Desktop/agent-swarm/reports/runtime/parallel_execution_v1_release_closeout.md) 中的 canonical closeout
- [reports/runtime/runtime_release_index.yaml](/mnt/c/Users/yuyix/Desktop/agent-swarm/reports/runtime/runtime_release_index.yaml) 中的 release index
- [reports/runtime/parallel_execution_release_reconciliation.md](/mnt/c/Users/yuyix/Desktop/agent-swarm/reports/runtime/parallel_execution_release_reconciliation.md) 中的 reconciliation state

## 写入内容（Writes）

- 不向 runtime repository 写入任何内容

## 依赖项（Depends On）

- canonical release closeout 保持唯一
- reconciliation documents 正确降级旧 closeouts
- repository README 持续指向同一组 canonical release sources

## 不变量（Invariants）

- 当前 released runtime baseline 必须唯一
- canonical release truth 不得从 superseded closeouts 反推
- reconciliation state 必须覆盖相互冲突的历史 closeout status

## 变更影响（Impact If Changed）

- baseline 变化会影响 ontology status labels
- baseline 变化会影响引用当前 release truth 的 flow 与 entity notes
- reconciliation 变化可能在不改 runtime code 的情况下改变 source status

## 未知项（Unknowns）

- 未来运行时发布（runtime release）是否仍会保持 `README + release closeout + release index + reconciliation` 这组 canonical source 结构。
