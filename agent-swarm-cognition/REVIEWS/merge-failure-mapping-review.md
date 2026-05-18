---
tags:
  - 审查
  - 合并失败
  - 失效链
aliases:
  - 合并失败映射完整性审查
---
# 合并失败映射完整性审查

## 审查范围

- [运行时事件集成](/mnt/c/Users/yuyix/Desktop/agent-swarm/agent-swarm-cognition/GOVERNANCE/runtime-event-integration.md)
- [合并失败映射](/mnt/c/Users/yuyix/Desktop/agent-swarm/agent-swarm-cognition/GOVERNANCE/merge-failure-mapping.md)
- [运行时事故映射](/mnt/c/Users/yuyix/Desktop/agent-swarm/agent-swarm-cognition/GOVERNANCE/runtime-incident-mapping.md)
- [认知评审闸门](/mnt/c/Users/yuyix/Desktop/agent-swarm/agent-swarm-cognition/GOVERNANCE/cognition-review-gate.md)

## 检查项

- `merge_failures_map_to_invalidation_chain`
- `affected_invariants_recorded`
- `affected_navigation_maps_recorded`
- `cognition_updates_required`

## 发现

### 发现 1

- 严重度：高
- `finding_type`: `protocol_gap`
- 结论：事件入口层只把 `merge_failure` 写成“优先进入”事故映射与合并失败映射，没有把“必须入链”写成强制条件。
- 证据：
  - [运行时事件集成](/mnt/c/Users/yuyix/Desktop/agent-swarm/agent-swarm-cognition/GOVERNANCE/runtime-event-integration.md:86) 仅写“应优先进入”
  - [运行时事件集成](/mnt/c/Users/yuyix/Desktop/agent-swarm/agent-swarm-cognition/GOVERNANCE/runtime-event-integration.md:135) 也仅写“优先进入” incident path
  - [运行时事件集成](/mnt/c/Users/yuyix/Desktop/agent-swarm/agent-swarm-cognition/GOVERNANCE/runtime-event-integration.md:69) 的标准事件结构没有对 `merge_failure` 强制 `affected_invalidation_chains` 非空

### 发现 2

- 严重度：高
- `finding_type`: `protocol_gap`
- 结论：评审闸门只检查三类列表“存在”，没有把 merge failure 专项要求的非空失效链、非空导航影响面与不变量记录纳入 gate。
- 证据：
  - [认知评审闸门](/mnt/c/Users/yuyix/Desktop/agent-swarm/agent-swarm-cognition/GOVERNANCE/cognition-review-gate.md:82) 允许三类列表为空
  - [认知评审闸门](/mnt/c/Users/yuyix/Desktop/agent-swarm/agent-swarm-cognition/GOVERNANCE/cognition-review-gate.md:117) 的通过条件没有 merge failure 专项校验
  - [合并失败映射](/mnt/c/Users/yuyix/Desktop/agent-swarm/agent-swarm-cognition/GOVERNANCE/merge-failure-mapping.md:99) 要求每个 merge failure 至少映射出 `violated_invariants`、`invalidation_chain`、`required_cognition_updates.affected_navigation_maps`
  - [合并失败映射](/mnt/c/Users/yuyix/Desktop/agent-swarm/agent-swarm-cognition/GOVERNANCE/merge-failure-mapping.md:105) 要求语义变化时导航入口不得为空

### 发现 3

- 严重度：中
- `finding_type`: `protocol_gap`
- 结论：文档作用域写的是 `merge/review failure`，但实际分类与入口只覆盖 merge 侧工件，`review failure` 还没有确定性落链模型。
- 证据：
  - [合并失败映射](/mnt/c/Users/yuyix/Desktop/agent-swarm/agent-swarm-cognition/GOVERNANCE/merge-failure-mapping.md:11) 明确写到 `merge/review failure`
  - [合并失败映射](/mnt/c/Users/yuyix/Desktop/agent-swarm/agent-swarm-cognition/GOVERNANCE/merge-failure-mapping.md:58) 的分类全部是 merge 语义
  - [合并失败映射](/mnt/c/Users/yuyix/Desktop/agent-swarm/agent-swarm-cognition/GOVERNANCE/merge-failure-mapping.md:67) 的 `runtime_location` 入口也没有 review 专用证据对象

## 检查结论

- `merge_failures_map_to_invalidation_chain`：未通过
- `affected_invariants_recorded`：部分通过
- `affected_navigation_maps_recorded`：部分通过
- `cognition_updates_required`：部分通过

## 审查结论

merge failure 已经具备专门映射文档，但“事件入口强制入链”与“gate 强制校验入链结果”都还没有完全落地，因此本项审查结论为：未通过。
