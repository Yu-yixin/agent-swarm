---
tags:
  - 治理
  - 分类收敛
  - 规范权威
aliases:
  - 分类权威收敛
---
# 分类权威收敛

## 目的与边界

本文件定义 runtime cognition governance 中的 taxonomy authority，用于收敛并行存在的 runtime event type、incident type、enforcement hook 与 review 结论类型。

## 规范来源

- [运行时事件集成](/mnt/c/Users/yuyix/Desktop/agent-swarm/agent-swarm-cognition/GOVERNANCE/runtime-event-integration.md)
- [运行时事故映射](/mnt/c/Users/yuyix/Desktop/agent-swarm/agent-swarm-cognition/GOVERNANCE/runtime-incident-mapping.md)
- [认知强制钩子](/mnt/c/Users/yuyix/Desktop/agent-swarm/agent-swarm-cognition/GOVERNANCE/cognition-enforcement-hooks.md)
- [治理评审产物](/mnt/c/Users/yuyix/Desktop/agent-swarm/agent-swarm-cognition/GOVERNANCE/governance-review-artifacts.md)
- [认知评审闸门](/mnt/c/Users/yuyix/Desktop/agent-swarm/agent-swarm-cognition/GOVERNANCE/cognition-review-gate.md)
- [治理路径唯一性审查](/mnt/c/Users/yuyix/Desktop/agent-swarm/agent-swarm-cognition/REVIEWS/governance-path-uniqueness-review.md)

## 规范权威规则

```yaml
taxonomy_authority:
  canonical:
    - runtime_event_type

derived_taxonomies:
  - incident_type
  - enforcement_hook
  - governance_review_type
```

## 约束规则

```yaml
derived_taxonomy:
  cannot_define:
    - independent_governance_ingress
```

## 各类 taxonomy 的职责

- `runtime_event_type`
  - 唯一决定本次变化属于哪一类 runtime event。
  - 是所有后续映射的上游 authority。
- `incident_type`
  - 只说明事故视角。
  - 不能决定是否绕过 `runtime_change`。
- `enforcement_hook`
  - 只说明关闭阻断视角。
  - 不能定义平行 update protocol。
- `governance_review_type`
  - 只说明评审结论，例如 `通过`、`驳回`、`需基线复核`。
  - 不能反向充当分类 authority。

## 收敛要求

- 所有 runtime / release / reconciliation 变化，必须先归入 `runtime_event_type`。
- 其他 taxonomy 只能引用、细化或阻断该分类结果。
- 不允许由 `incident_type`、`enforcement_hook` 或 `review_result.decision` 反向决定主路径。

## 验收规则

- `runtime_event_type` 是唯一 taxonomy authority
- derived taxonomy 不拥有 ingress 权
- 不存在平行 taxonomy ingress
- 不新增 ontology top-level category
