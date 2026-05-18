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

## 失效链示例

```text
worker validation
-> artifact trust
-> replay reuse
-> merge readiness
-> final gate
```
