---
tags:
  - 治理
  - 更新策略
aliases:
  - 更新策略
---
# 更新策略

## 更新触发器

- `contract_boundary_change`
- `canonical_baseline_change`
- `reconciliation_state_change`

## 非触发器

- raw code diff only
- new file only

## 必答问题

- `changed_entity`
- `changed_flow`
- `changed_invariant`
- `changed_artifact_edges`

## 更新方法

- Use invalidation-chain style.
- Update the smallest affected note set.
- Prefer changing canonical source pointers over copying new runtime prose.
- Preserve separation between runtime truth and cognition summary.

## 后续扩展 Gate

- `truth gate`
  - new note 必须能回指明确的 canonical runtime sources
- `ontology gate`
  - new note 不得隐式创建新的 ontology category
- `navigation gate`
  - new note 必须提高导航可达性，而不是复制现有 trust relationship
- `language gate`
  - 标题、tags 与正文主表达必须继续保持中文优先
- `entropy gate`
  - new note 不得造成 note sprawl、重复失效链或 feature catalog 行为

## 失效链示例

```text
worker validation
-> artifact trust
-> replay reuse
-> merge readiness
-> final gate
```
