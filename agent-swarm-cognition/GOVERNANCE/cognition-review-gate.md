---
tags:
  - 治理
  - 评审闸门
  - 确定性
---
# 认知评审闸门

## 目的与边界

本文件定义认知更新进入修改阶段之前的确定性评审闸门（cognition review gate），用于阻断协议绕过、未分类 truth source、未闭合 incident path 与 ontology drift。

本闸门是 protocol driven、review gated、runtime truth constrained、deterministic 的治理入口，不是 reviewer 自由发挥清单。

## 规范来源

- [UPDATE_POLICY.md](/mnt/c/Users/yuyix/Desktop/agent-swarm/agent-swarm-cognition/UPDATE_POLICY.md)
- [ONTOLOGY.md](/mnt/c/Users/yuyix/Desktop/agent-swarm/agent-swarm-cognition/ONTOLOGY.md)
- [NOTE_CONTRACTS.md](/mnt/c/Users/yuyix/Desktop/agent-swarm/agent-swarm-cognition/NOTE_CONTRACTS.md)
- [LANGUAGE_POLICY.md](/mnt/c/Users/yuyix/Desktop/agent-swarm/agent-swarm-cognition/LANGUAGE_POLICY.md)
- [CURRENT_BASELINE.md](/mnt/c/Users/yuyix/Desktop/agent-swarm/agent-swarm-cognition/CURRENT_BASELINE.md)
- [认知更新协议](/mnt/c/Users/yuyix/Desktop/agent-swarm/agent-swarm-cognition/GOVERNANCE/cognition-update-protocol.md)
- [治理评审产物](/mnt/c/Users/yuyix/Desktop/agent-swarm/agent-swarm-cognition/GOVERNANCE/governance-review-artifacts.md)
- [认知失真检测](/mnt/c/Users/yuyix/Desktop/agent-swarm/agent-swarm-cognition/GOVERNANCE/cognition-drift-detection.md)
- [运行时事故映射](/mnt/c/Users/yuyix/Desktop/agent-swarm/agent-swarm-cognition/GOVERNANCE/runtime-incident-mapping.md)
- [运行时变更分类](/mnt/c/Users/yuyix/Desktop/agent-swarm/agent-swarm-cognition/GOVERNANCE/runtime-change-classification.md)
- [规范运行时入口](/mnt/c/Users/yuyix/Desktop/agent-swarm/agent-swarm-cognition/GOVERNANCE/canonical-runtime-ingress.md)
- [强制失效链映射](/mnt/c/Users/yuyix/Desktop/agent-swarm/agent-swarm-cognition/GOVERNANCE/mandatory-invalidation-mapping.md)
- [闸门验证的真相分类](/mnt/c/Users/yuyix/Desktop/agent-swarm/agent-swarm-cognition/GOVERNANCE/gate-verified-truth-classification.md)
- [治理路径收敛](/mnt/c/Users/yuyix/Desktop/agent-swarm/agent-swarm-cognition/GOVERNANCE/governance-path-convergence.md)

## 闸门在生命周期中的位置

闸门位置固定为：

```text
runtime_change
-> governance_review_artifact
-> cognition_review_gate
-> cognition_update
-> drift_review
```

未通过闸门前，不得进入 `cognition_update`。

## 闸门输入与输出

### 输入

闸门输入必须同时包含：

- `runtime_change`
- `required_cognition_updates`
- `governance_review`

任一缺失，直接驳回。

### 输出

闸门只允许输出以下三类结论：

- `通过`
- `驳回`
- `需基线复核`

## 必需检查项总表

```yaml
review_gate:
  required:
    - runtime_change_present
    - required_cognition_updates_present
    - truth_sources_classified
    - no_protocol_bypass
    - no_unclassified_reconciliation_source
    - no_ontology_drift
    - invalidation_chain_exists
    - affected_invariants_exist
    - affected_navigation_maps_exist
    - CURRENT_BASELINE_updated
    - truth_classification_updated
    - reconciliation_source_classified
```

## 检查项定义

### `runtime_change_present`

- `changed_entity`、`changed_flow`、`changed_invariant`、`changed_artifact_edges` 必须显式回答。
- 不允许靠默认值、省略字段或模糊自然语言代替。

### `required_cognition_updates_present`

- `affected_notes`、`affected_navigation_maps`、`affected_invalidation_chains` 必须显式写出列表或空列表。
- 不允许只写“按需更新”。

### `truth_sources_classified`

- 本次用到的所有 truth source 都必须在 [CURRENT_BASELINE.md](/mnt/c/Users/yuyix/Desktop/agent-swarm/agent-swarm-cognition/CURRENT_BASELINE.md) 中获得显式状态分类。
- 允许的 `truth_status` 只有 `current`、`historical`、`superseded`、`reconciliation`。

### `no_protocol_bypass`

- incident path、baseline review path、drift repair path 都不得绕过 `governance_review` 与闸门直接改 note。
- 任何“先改 note 再补治理说明”的路径都视为 bypass。

### `no_unclassified_reconciliation_source`

- 一旦使用 `reconciliation` 文档或 `reconciliation state` 解释当前真相，必须在评审产物中显式列出。
- 若该来源未在 `CURRENT_BASELINE.md` 中获得显式 `reconciliation` 状态，直接阻断。

### `no_ontology_drift`

- 不得新增 ontology top-level category。
- 不得混写 `entity + flow`。
- 不得把基础实现参照写成 current。
- 不得复制 baseline。

### `invalidation_chain_exists`

- 若 `runtime_event_type=merge_failure`，则 `affected_invalidation_chains` 不得为空。
- 且必须指向既有失效链入口。

### `affected_invariants_exist`

- 若 `runtime_event_type=merge_failure`，则 `affected_invariants` 不得为空。
- 且必须引用既有治理不变量。

### `affected_navigation_maps_exist`

- 若 `runtime_event_type=merge_failure`，则 `affected_navigation_maps` 不得为空。
- 且必须引用既有人工维护导航入口。

### `CURRENT_BASELINE_updated`

- 若 `runtime_event_type=reconciliation_update`，则必须显式验证 `CURRENT_BASELINE` 已更新。
- 口头声明或计划更新不算通过。

### `truth_classification_updated`

- 若 `runtime_event_type=reconciliation_update`，则必须显式验证 truth classification 已更新。
- 该更新不得依赖 reconstructed truth 或 closeout duplication。

### `reconciliation_source_classified`

- 若本次使用了 reconciliation source，则该来源必须在 `CURRENT_BASELINE.md` 中显式标记为 `reconciliation`。

## 事故路径封口规则

- incident mapping 完成后，必须继续生成 `runtime_change`、`required_cognition_updates` 与 `governance_review`。
- 在这三者齐备前，不得修改 cognition notes。
- incident path 通过闸门前，只能停留在治理输入阶段，不能进入认知更新阶段。

## 通过条件与驳回条件

### 通过条件

- 必需检查项全部通过
- 本次使用的 truth source 都已分类
- 若使用了 `reconciliation` 来源，也已显式列出并限定其裁定角色
- 本次更新范围保持最小，且未突破现有 ontology 边界

### 驳回条件

- 缺少 `runtime_change`
- 缺少 `required_cognition_updates`
- 缺少 `governance_review`
- 存在 protocol bypass
- 存在未分类 truth source
- 存在未分类 `reconciliation` 来源
- 存在 ontology drift
- merge failure 缺少失效链、不变量或导航入口
- `runtime_event_type=reconciliation_update` 时缺少 `CURRENT_BASELINE_updated`、`truth_classification_updated` 或 `reconciliation_source_classified`

### 需基线复核条件

- 当前来源状态冲突
- 发布指针冲突
- `reconciliation` 结论改变 `current`、`historical` 或 `superseded` 边界
- 需要依赖未澄清来源才能建立当前真相

## 通过后的更新纪律

- 闸门通过只表示“允许开始更新 cognition”。
- 更新必须继续遵守 [认知更新协议](/mnt/c/Users/yuyix/Desktop/agent-swarm/agent-swarm-cognition/GOVERNANCE/cognition-update-protocol.md) 的最小更新面原则。
- 不得在闸门通过后擅自扩写为 feature catalog、semantic graph 或 planner layer。

## 更新后的失真复核

- 完成 cognition update 后，必须执行 drift review。
- drift review 至少覆盖六类 drift signal。
- 若 drift review 发现新的导航失效、失效链断裂或来源状态错误，则本次更新不得视为完成。

## 禁止事项

- 禁止把闸门写成启发式建议清单
- 禁止用人工智能推理替代规范来源引用
- 禁止引入 semantic memory、autonomous reasoning、autonomous linking
- 禁止要求自动生成关系
- 禁止把 `reconciliation` 当成当前运行时事实源
