---
tags:
  - 治理
  - 强制钩子
  - 工程使用
---
# 认知强制钩子

## 目的与边界

本文件定义运行时变化的治理关闭条件（closure condition），用于规定哪些 runtime change 在工程上不能视为完成，直到 cognition workflow 相关步骤完成。

本文件定义的是 workflow closure rule，不是 runtime repo 自动化实现说明。

## 规范来源

- [当前基线](/mnt/c/Users/yuyix/Desktop/agent-swarm/agent-swarm-cognition/CURRENT_BASELINE.md)
- [认知更新协议](/mnt/c/Users/yuyix/Desktop/agent-swarm/agent-swarm-cognition/GOVERNANCE/cognition-update-protocol.md)
- [治理评审产物](/mnt/c/Users/yuyix/Desktop/agent-swarm/agent-swarm-cognition/GOVERNANCE/governance-review-artifacts.md)
- [认知评审闸门](/mnt/c/Users/yuyix/Desktop/agent-swarm/agent-swarm-cognition/GOVERNANCE/cognition-review-gate.md)
- [运行时事故映射](/mnt/c/Users/yuyix/Desktop/agent-swarm/agent-swarm-cognition/GOVERNANCE/runtime-incident-mapping.md)
- [运行时变更分类](/mnt/c/Users/yuyix/Desktop/agent-swarm/agent-swarm-cognition/GOVERNANCE/runtime-change-classification.md)
- [认知失真检测](/mnt/c/Users/yuyix/Desktop/agent-swarm/agent-swarm-cognition/GOVERNANCE/cognition-drift-detection.md)
- [docs/runtime/runtime_contract.md](/mnt/c/Users/yuyix/Desktop/agent-swarm/docs/runtime/runtime_contract.md)
- [docs/runtime/merge_gate_contract.md](/mnt/c/Users/yuyix/Desktop/agent-swarm/docs/runtime/merge_gate_contract.md)
- [docs/runtime/failure_recovery_contract.md](/mnt/c/Users/yuyix/Desktop/agent-swarm/docs/runtime/failure_recovery_contract.md)
- [docs/runtime/replay_state_contract.md](/mnt/c/Users/yuyix/Desktop/agent-swarm/docs/runtime/replay_state_contract.md)
- [docs/runtime/artifact_trust_contract.md](/mnt/c/Users/yuyix/Desktop/agent-swarm/docs/runtime/artifact_trust_contract.md)
- [docs/runtime/supervisor_digest_contract.md](/mnt/c/Users/yuyix/Desktop/agent-swarm/docs/runtime/supervisor_digest_contract.md)
- [失效链索引](/mnt/c/Users/yuyix/Desktop/agent-swarm/agent-swarm-cognition/current-system-structure/失效链索引.md)
- [工作者校验到最终闸门失效链](/mnt/c/Users/yuyix/Desktop/agent-swarm/agent-swarm-cognition/current-system-structure/05-change-impact/工作者校验到最终闸门失效链.md)
- [当前运行时基线](/mnt/c/Users/yuyix/Desktop/agent-swarm/agent-swarm-cognition/current-system-structure/00-baseline/当前运行时基线.md)

## 钩子在治理生命周期中的位置

强制钩子只负责规定何时 runtime change 不能闭合，固定生命周期为：

```text
runtime_change
-> required_cognition_updates
-> governance_review
-> cognition_review_gate
-> cognition_update
-> drift_review
-> runtime_change_closed
```

## 强制钩子分类

```yaml
enforcement_hooks:
  - runtime_contract_change
  - invalidation_chain_change
  - artifact_schema_change
  - merge_gate_change
  - reconciliation_change
```

## 统一强制规则

```yaml
rule:
  runtime_change:
    cannot_be_closed:
      before:
        - governance_review
        - cognition_review_gate
```

这些 hook 命中后，runtime change 不得以“代码已改”“runtime 已恢复”或“closeout 已写”视为完成。

## 五类钩子的触发条件与阻断条件

### `runtime_contract_change`

- 绑定 `runtime_change` 与 `required_cognition_updates`
- 命中后若缺少 `governance_review` 或 `cognition_review_gate`，不得闭合

### `invalidation_chain_change`

- 只在传播语义、主链顺序或阻断结论变化时命中
- 命中后若未完成相关 `drift_review`，不得闭合

### `artifact_schema_change`

- 绑定 artifact lineage、trust path 与 `affected_navigation_maps`
- 若 schema 变化未进入治理评审，不得闭合

### `merge_gate_change`

- 不只指 `merge_gate.yaml` schema 改动，也包括 merge readiness rule、cleanup gating、auto-merge safety boundary 的变化
- 命中后若相关失效链与导航解释未复核，不得闭合

### `reconciliation_change`

- 只要 `current / historical / superseded / reconciliation` 的状态边界变化，就命中
- 命中后必须先完成基线与评审，不得先改 notes 再补分类

## 阻断条件

- 缺少 `runtime_change`
- 缺少 `required_cognition_updates`
- 缺少 `governance_review`
- 缺少 `cognition_review_gate`
- 使用未分类 truth source
- 命中 drift signal 但未完成 drift review

## 日常工程使用

- 修改 `docs/runtime/*.md` 后，如触发 `runtime_contract_change` 或 `artifact_schema_change`，PR 或 closeout 不得视为闭合。
- 发现 merge gate、auto merge 或 final gate 语义变化后，如影响现有导航或失效链，必须命中 `merge_gate_change` hook。
- 调整失效链主链或传播解释后，必须命中 `invalidation_chain_change` hook，不能只改索引文本。
- 发布对账更新后，必须命中 `reconciliation_change` hook，并同步 truth classification。

## 与既有治理入口的衔接

- [认知评审闸门](/mnt/c/Users/yuyix/Desktop/agent-swarm/agent-swarm-cognition/GOVERNANCE/cognition-review-gate.md) 负责“怎么审”
- 本文件负责“哪些 runtime change 不经审就不能关闭”
- 本文件不重写完整协议，只复用 [认知更新协议](/mnt/c/Users/yuyix/Desktop/agent-swarm/agent-swarm-cognition/GOVERNANCE/cognition-update-protocol.md) 的生命周期与阻断逻辑

## 禁止事项

- 禁止把强制钩子写成 runtime 自动执行器
- 禁止引入 semantic memory、autonomous reasoning、AI generated relationships
- 禁止把 `reconciliation` 写成第五种 truth class
- 禁止放宽 deterministic、manually curated navigation 约束

## 验收规则

- 五类 enforcement hooks 必须固定存在
- `cannot_be_closed` 规则必须明确要求 `governance_review` 与 `cognition_review_gate`
- hook 文档不得与 review gate 重复定义审核项
- hook 文档必须能落到日常工程关闭条件
