---
tags:
  - 治理
  - 真相分类
  - 闸门验证
---
# 闸门验证的真相分类

## 目的与边界

本文件定义 reconciliation-related truth classification 的 gate-verified discipline，用于把“CURRENT_BASELINE 已更新”从口头宣告收紧为显式验证结果。

## 规范来源

- [当前基线](/mnt/c/Users/yuyix/Desktop/agent-swarm/agent-swarm-cognition/CURRENT_BASELINE.md)
- [发布对齐协议](/mnt/c/Users/yuyix/Desktop/agent-swarm/agent-swarm-cognition/GOVERNANCE/release-alignment-protocol.md)
- [治理评审产物](/mnt/c/Users/yuyix/Desktop/agent-swarm/agent-swarm-cognition/GOVERNANCE/governance-review-artifacts.md)
- [认知评审闸门](/mnt/c/Users/yuyix/Desktop/agent-swarm/agent-swarm-cognition/GOVERNANCE/cognition-review-gate.md)
- [认知强制钩子](/mnt/c/Users/yuyix/Desktop/agent-swarm/agent-swarm-cognition/GOVERNANCE/cognition-enforcement-hooks.md)
- [发布对齐完整性审查](/mnt/c/Users/yuyix/Desktop/agent-swarm/agent-swarm-cognition/REVIEWS/release-alignment-review.md)

## 关闭规则

```yaml
reconciliation_change:
  cannot_close_without:
    - CURRENT_BASELINE_update
    - truth_classification_update
    - governance_review_verification
```

## review gate 必需检查

```yaml
review_gate:
  must_verify:
    - CURRENT_BASELINE_updated
    - truth_classification_updated
    - reconciliation_source_classified
```

## 标准验证结构

```yaml
governance_review_verification:
  CURRENT_BASELINE_updated:
  truth_classification_updated:
  reconciliation_source_classified:
```

## 规则解释

- `CURRENT_BASELINE_updated`
  - 相关 reconciliation change 已显式更新 [CURRENT_BASELINE.md](/mnt/c/Users/yuyix/Desktop/agent-swarm/agent-swarm-cognition/CURRENT_BASELINE.md)。
- `truth_classification_updated`
  - 相关来源的 `current`、`historical`、`superseded`、`reconciliation` 状态边界已显式更新。
- `reconciliation_source_classified`
  - 本次使用到的 reconciliation source 已在 `CURRENT_BASELINE.md` 中被标记为 `reconciliation`。

## 真相边界要求

- 不得以 historical closeout 重建当前真相。
- 不得复制 closeout 内容作为 gate 证明。
- 不得把基础实现参照写成 truth classification 更新证据。

## 验收规则

- `CURRENT_BASELINE_update` 必须被 gate 验证
- `truth_classification_update` 必须被 gate 验证
- reconciliation source 必须显式分类
- 不得出现 reconstructed truth
