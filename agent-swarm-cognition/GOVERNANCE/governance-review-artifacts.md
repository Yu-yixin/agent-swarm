---
tags:
  - 治理
  - 评审产物
  - 更新闭环
---
# 治理评审产物

## 目的与边界

本文件定义认知治理中的标准评审产物（governance review artifact），用于把运行时变化、影响面判断、真相来源分类与失真检查压缩成一份可审查、可阻断、可追溯的结构化治理输入。

本文件只定义：

- 运行时变化到治理产物的结构化承接
- 治理产物到认知评审闸门的确定性输入

本文件不做：

- 语义记忆（semantic memory）
- 自主知识生成（autonomous knowledge generation）
- 自动关系生成
- 规划器驱动认知扩张（planner-driven cognition expansion）

## 规范来源

- [UPDATE_POLICY.md](/mnt/c/Users/yuyix/Desktop/agent-swarm/agent-swarm-cognition/UPDATE_POLICY.md)
- [ONTOLOGY.md](/mnt/c/Users/yuyix/Desktop/agent-swarm/agent-swarm-cognition/ONTOLOGY.md)
- [NOTE_CONTRACTS.md](/mnt/c/Users/yuyix/Desktop/agent-swarm/agent-swarm-cognition/NOTE_CONTRACTS.md)
- [LANGUAGE_POLICY.md](/mnt/c/Users/yuyix/Desktop/agent-swarm/agent-swarm-cognition/LANGUAGE_POLICY.md)
- [CURRENT_BASELINE.md](/mnt/c/Users/yuyix/Desktop/agent-swarm/agent-swarm-cognition/CURRENT_BASELINE.md)
- [认知更新协议](/mnt/c/Users/yuyix/Desktop/agent-swarm/agent-swarm-cognition/GOVERNANCE/cognition-update-protocol.md)
- [认知失真检测](/mnt/c/Users/yuyix/Desktop/agent-swarm/agent-swarm-cognition/GOVERNANCE/cognition-drift-detection.md)
- [运行时事故映射](/mnt/c/Users/yuyix/Desktop/agent-swarm/agent-swarm-cognition/GOVERNANCE/runtime-incident-mapping.md)
- [运行时变更分类](/mnt/c/Users/yuyix/Desktop/agent-swarm/agent-swarm-cognition/GOVERNANCE/runtime-change-classification.md)
- [认知评审闸门](/mnt/c/Users/yuyix/Desktop/agent-swarm/agent-swarm-cognition/GOVERNANCE/cognition-review-gate.md)
- [规范运行时入口](/mnt/c/Users/yuyix/Desktop/agent-swarm/agent-swarm-cognition/GOVERNANCE/canonical-runtime-ingress.md)
- [分类权威收敛](/mnt/c/Users/yuyix/Desktop/agent-swarm/agent-swarm-cognition/GOVERNANCE/taxonomy-authority-convergence.md)
- [闸门验证的真相分类](/mnt/c/Users/yuyix/Desktop/agent-swarm/agent-swarm-cognition/GOVERNANCE/gate-verified-truth-classification.md)
- [docs/runtime/runtime_contract.md](/mnt/c/Users/yuyix/Desktop/agent-swarm/docs/runtime/runtime_contract.md)
- [docs/runtime/failure_recovery_contract.md](/mnt/c/Users/yuyix/Desktop/agent-swarm/docs/runtime/failure_recovery_contract.md)
- [docs/runtime/replay_state_contract.md](/mnt/c/Users/yuyix/Desktop/agent-swarm/docs/runtime/replay_state_contract.md)
- [docs/runtime/merge_gate_contract.md](/mnt/c/Users/yuyix/Desktop/agent-swarm/docs/runtime/merge_gate_contract.md)
- [reports/runtime/runtime_release_index.yaml](/mnt/c/Users/yuyix/Desktop/agent-swarm/reports/runtime/runtime_release_index.yaml)
- [reports/runtime/parallel_execution_release_reconciliation.md](/mnt/c/Users/yuyix/Desktop/agent-swarm/reports/runtime/parallel_execution_release_reconciliation.md)

## 生命周期位置

治理评审产物在生命周期中的位置固定为：

```text
runtime_change
-> governance_review_artifact
-> cognition_review_gate
-> cognition_update
-> drift_review
```

`governance_review` 是强制中间产物，不是可选说明页。没有它，就不得修改任何 cognition notes。

## 标准治理评审结构

每次 cognition update 之前，必须先生成以下结构：

```yaml
governance_review:
  runtime_change:
  runtime_event_type:
  derived_taxonomies:
  changed_entity:
  changed_flow:
  changed_invariant:
  changed_artifact_edges:

  affected_invariants:
  affected_notes:
  affected_navigation_maps:
  affected_invalidation_chains:

  truth_sources_used:
  reconciliation_sources_used:
  governance_review_verification:

  cognition_drift_checks:
  review_result:
```

## 字段填写规则

### 运行时变化字段

- `runtime_change`
  - 引用 canonical `runtime_change` 记录本身，不得把它重定义为“入口类型”字段。
- `runtime_event_type`
  - 填写本次变化对应的唯一 runtime event type。
- `derived_taxonomies`
  - 如需记录 `incident_type`、`enforcement_hook` 或其他派生分类，只能写在这里。
  - 派生分类不得拥有独立 ingress。
- `changed_entity`
  - 必须显式回答是否有实体职责、输入输出、状态或契约变化。
- `changed_flow`
  - 必须显式回答是否有执行顺序、闸门顺序、阻断顺序或恢复顺序变化。
- `changed_invariant`
  - 必须显式回答是否有治理不变量变化。
- `changed_artifact_edges`
  - 必须显式回答是否有工件边、信任传播边或失效传播边变化。

### 认知影响字段

- `affected_invariants`
  - 只列本次变化直接破坏、重判或需要重新验证的既有治理不变量。
- `affected_notes`
  - 只列直接受影响的主 note。
- `affected_navigation_maps`
  - 只列必须调整的导航入口，例如信任地图、层级地图、失效链索引。
- `affected_invalidation_chains`
  - 只列需要复核的既有失效链入口。

### 来源字段

- `truth_sources_used`
  - 只记录本次判断真正使用到的 canonical runtime sources。
  - 每项至少要说明 `path`、`status`、`why_used`。
  - 允许的 `status` 只有 `current`、`historical`、`superseded`、`reconciliation`。
- `reconciliation_sources_used`
  - 只在本次确实使用 `reconciliation` 来源时填写。
  - 每项至少要说明 `path`、`classification`、`conflict_resolved`。
  - 不得把 `reconciliation` 混入普通 truth source 列表后不说明其对账角色。
- `governance_review_verification`
  - 用于记录 gate-verifiable 的 truth boundary 结果。
  - 至少应覆盖：
    - `CURRENT_BASELINE_updated`
    - `truth_classification_updated`
    - `reconciliation_source_classified`

### 失真检查字段

- `cognition_drift_checks`
  - 必须至少覆盖 [认知失真检测](/mnt/c/Users/yuyix/Desktop/agent-swarm/agent-swarm-cognition/GOVERNANCE/cognition-drift-detection.md) 中定义的六类 drift signal。
  - 每项只允许记录 `命中`、`未命中` 或 `证据不足`。
  - 不允许只写一句“已检查”。

### 结论字段

- `review_result`
  - 至少包含 `decision`、`blockers`、`next_step`。
  - 允许的 `decision` 只有：
    - `通过`
    - `驳回`
    - `需基线复核`

## 来源分类纪律

- 每个 runtime truth source 都必须先在 [CURRENT_BASELINE.md](/mnt/c/Users/yuyix/Desktop/agent-swarm/agent-swarm-cognition/CURRENT_BASELINE.md) 中获得显式 `truth_status`。
- `reconciliation` 来源只用于裁定 `current`、`historical`、`superseded` 的状态边界，不得单独建立当前执行流、实体职责或治理不变量语义。
- 基础实现参照可以用于实现背景对照，但它们不是 `truth_status`，不得写入 `truth_sources_used` 作为当前发布真相依据。
- 未分类来源不得进入 `truth_sources_used`、`reconciliation_sources_used` 或 `review_result` 结论。

## 事故路径闭环规则

- 若本次更新来自 incident path，则必须先完成 `incident` 结构。
- incident path 完成后，必须继续生成 `runtime_change`、`required_cognition_updates` 与 `governance_review`。
- incident mapping 不得直接修改 cognition notes。
- 只有在治理评审产物完整后，incident path 才能进入认知评审闸门。

## 失真检查记录规则

- `cognition_drift_checks` 必须至少逐条记录：
  - `deleted_runtime_contract_reference`
  - `invalid_navigation_target`
  - `nonexistent_invariant`
  - `stale_runtime_flow`
  - `broken_invalidation_chain`
  - `orphan_navigation_node`
- 若任一检查命中且影响当前发布真相、导航入口或失效链主链，则 `review_result` 不得直接为 `通过`。

## 评审结论规则

- 若本次变化涉及当前来源状态、发布指针、`reconciliation` 冲突或当前真相边界不清，则 `review_result.decision` 必须为 `需基线复核`。
- 若缺少 `runtime_change`、`required_cognition_updates`、来源状态分类或失真检查记录，则 `review_result.decision` 必须为 `驳回`。
- 若本次属于 `merge_failure`，且 `affected_invalidation_chains`、`affected_invariants` 或 `affected_navigation_maps` 为空，则 `review_result.decision` 必须为 `驳回`。
- 若本次属于 `reconciliation_change`，且 `CURRENT_BASELINE_updated`、`truth_classification_updated` 或 `reconciliation_source_classified` 任一缺失，则 `review_result.decision` 必须为 `驳回`。
- 只有在协议字段完整、来源分类完整、失真检查完整且未命中阻断项时，`review_result.decision` 才可为 `通过`。

## 禁止事项与验收规则

### 禁止事项

- 禁止把治理评审产物写成说明性长文或 closeout 摘抄
- 禁止引入 semantic memory、autonomous linking、AI generated relationships
- 禁止引入 planner speculation 或 planner-driven cognition expansion
- 禁止以未分类来源支撑 review 结论
- 禁止跳过 `governance_review` 直接进入 cognition update

### 验收规则

- 标题、章节、标签必须为中文，英文术语只能作为括号映射
- `governance_review` 结构必须完整
- `truth_sources_used` 与 `reconciliation_sources_used` 必须可追溯到规范来源
- incident path 不得绕过治理评审产物
- 产物结论必须能被 [认知评审闸门](/mnt/c/Users/yuyix/Desktop/agent-swarm/agent-swarm-cognition/GOVERNANCE/cognition-review-gate.md) 直接消费
