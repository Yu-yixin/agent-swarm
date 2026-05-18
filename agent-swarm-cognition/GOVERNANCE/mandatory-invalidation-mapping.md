---
tags:
  - 治理
  - 强制失效链
  - 合并失败
aliases:
  - 强制失效链映射
---
# 强制失效链映射

## 目的与边界

本文件定义 merge/review failure 的强制失效链映射规则，用于把 failure closure 从“优先入链”收紧为“未入链不得关闭”。

本文件只定义：

- merge/review failure 的最小必需映射结果
- 哪些字段必须非空
- review gate 如何显式验证这些结果

本文件不做：

- 新建语义链
- 自动推断关系
- 以日志或 closeout 反推链条

## 规范来源

- [合并失败映射](/mnt/c/Users/yuyix/Desktop/agent-swarm/agent-swarm-cognition/GOVERNANCE/merge-failure-mapping.md)
- [运行时事件集成](/mnt/c/Users/yuyix/Desktop/agent-swarm/agent-swarm-cognition/GOVERNANCE/runtime-event-integration.md)
- [运行时事故映射](/mnt/c/Users/yuyix/Desktop/agent-swarm/agent-swarm-cognition/GOVERNANCE/runtime-incident-mapping.md)
- [认知评审闸门](/mnt/c/Users/yuyix/Desktop/agent-swarm/agent-swarm-cognition/GOVERNANCE/cognition-review-gate.md)
- [治理评审产物](/mnt/c/Users/yuyix/Desktop/agent-swarm/agent-swarm-cognition/GOVERNANCE/governance-review-artifacts.md)
- [认知更新协议](/mnt/c/Users/yuyix/Desktop/agent-swarm/agent-swarm-cognition/GOVERNANCE/cognition-update-protocol.md)
- [合并失败映射完整性审查](/mnt/c/Users/yuyix/Desktop/agent-swarm/agent-swarm-cognition/REVIEWS/merge-failure-mapping-review.md)

## 强制规则

```yaml
merge_failure:
  cannot_close_without:
    - invalidation_chain_non_empty
    - affected_invariants_non_empty
    - affected_navigation_maps_non_empty
```

## 评审闸门强制验证

```yaml
review_gate:
  must_verify:
    - invalidation_chain_exists
    - affected_invariants_exist
    - affected_navigation_maps_exist
```

## 非空规则解释

- `invalidation_chain_non_empty`
  - `required_cognition_updates.affected_invalidation_chains` 不得为空。
  - 必须指向既有失效链入口。
- `affected_invariants_non_empty`
  - `violated_invariants` 不得为空。
  - 必须引用既有治理不变量。
- `affected_navigation_maps_non_empty`
  - `required_cognition_updates.affected_navigation_maps` 不得为空。
  - 只能引用既有人工维护导航入口。

## 无法映射时的处理

- 若 merge/review failure 无法映射到既有失效链入口，结论只能是：
  - `驳回`
  - `需基线复核`
  - `治理缺口`
- 不允许以空链、空不变量或空导航入口通过 gate。

## 评审失败处理规则

- 若 runtime repository 中尚无可追溯的 review-specific runtime artifact，则该 failure 仍不得口头关闭。
- 此时只能将其视为需要补足 deterministic mapping 的治理缺口，不得以“暂不入链”通过。

## 验收规则

- merge/review failure 一律强制入链
- 失效链、不变量、导航入口三者必须同时非空
- review gate 必须显式验证这三项
- navigation 仍保持 deterministic、manually curated
