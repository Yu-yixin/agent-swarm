---
tags:
  - 治理
  - 路径收敛
  - 一致性
aliases:
  - 治理路径收敛
---
# 治理路径收敛

## 目的与边界

本文件定义 runtime cognition governance 的 path convergence 规则，用于消除平行 review path、duplicated update protocol 与 competing truth classification path。

## 规范来源

- [规范运行时入口](/mnt/c/Users/yuyix/Desktop/agent-swarm/agent-swarm-cognition/GOVERNANCE/canonical-runtime-ingress.md)
- [认知更新协议](/mnt/c/Users/yuyix/Desktop/agent-swarm/agent-swarm-cognition/GOVERNANCE/cognition-update-protocol.md)
- [治理评审产物](/mnt/c/Users/yuyix/Desktop/agent-swarm/agent-swarm-cognition/GOVERNANCE/governance-review-artifacts.md)
- [认知评审闸门](/mnt/c/Users/yuyix/Desktop/agent-swarm/agent-swarm-cognition/GOVERNANCE/cognition-review-gate.md)
- [分类权威收敛](/mnt/c/Users/yuyix/Desktop/agent-swarm/agent-swarm-cognition/GOVERNANCE/taxonomy-authority-convergence.md)
- [治理路径唯一性审查](/mnt/c/Users/yuyix/Desktop/agent-swarm/agent-swarm-cognition/REVIEWS/governance-path-uniqueness-review.md)

## 规范路径规则

```yaml
governance_paths:
  canonical:
    - runtime_change

  forbidden:
    - parallel_review_path
    - duplicated_update_protocol
    - competing_truth_classification_path
```

## 路径收敛要求

- 所有治理文档都必须回收到 `runtime_change`。
- 其他局部文档只允许提供：
  - 派生视图
  - 关闭阻断
  - 局部验证
  - 证据补充
- 不允许任何局部文档再定义一条完整 lifecycle。

## 术语收敛要求

- 基线复核结论统一使用 `需基线复核`。
- 不再并行使用 `转基线复核` 作为第二套输出语义。
- `runtime_change` 只表示 canonical input object，不再兼作“入口类型”字段名。

## 验收规则

- 没有 parallel review path
- 没有 duplicated update protocol
- 没有 competing truth classification path
- 没有 terminology split 引发的新 authority
