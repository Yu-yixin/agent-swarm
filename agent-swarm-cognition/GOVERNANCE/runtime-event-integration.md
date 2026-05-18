---
tags:
  - 治理
  - 事件集成
  - 工作流闭环
---
# 运行时事件集成

## 目的与边界

本文件定义运行时工作流（runtime workflow）与认知工作流（cognition workflow）的集成入口，用于规定哪些运行时事件必须进入认知治理闭环。

本文件只定义：

- 哪些 runtime event 必须触发 cognition workflow
- 这些事件至少要映射到哪些认知影响面
- 这些事件后续必须经过哪些治理动作

本文件不做：

- 语义记忆（semantic memory）
- 自主推理（autonomous reasoning）
- AI 生成关系（AI generated relationships）
- 自动知识生成（automatic knowledge generation）
- 规划器认知映射（planner cognition mapping）
- 自演化本体（self-evolving ontology）

## 规范来源

- [当前基线](/mnt/c/Users/yuyix/Desktop/agent-swarm/agent-swarm-cognition/CURRENT_BASELINE.md)
- [认知更新协议](/mnt/c/Users/yuyix/Desktop/agent-swarm/agent-swarm-cognition/GOVERNANCE/cognition-update-protocol.md)
- [治理评审产物](/mnt/c/Users/yuyix/Desktop/agent-swarm/agent-swarm-cognition/GOVERNANCE/governance-review-artifacts.md)
- [认知评审闸门](/mnt/c/Users/yuyix/Desktop/agent-swarm/agent-swarm-cognition/GOVERNANCE/cognition-review-gate.md)
- [运行时事故映射](/mnt/c/Users/yuyix/Desktop/agent-swarm/agent-swarm-cognition/GOVERNANCE/runtime-incident-mapping.md)
- [运行时变更分类](/mnt/c/Users/yuyix/Desktop/agent-swarm/agent-swarm-cognition/GOVERNANCE/runtime-change-classification.md)
- [认知失真检测](/mnt/c/Users/yuyix/Desktop/agent-swarm/agent-swarm-cognition/GOVERNANCE/cognition-drift-detection.md)
- [规范运行时入口](/mnt/c/Users/yuyix/Desktop/agent-swarm/agent-swarm-cognition/GOVERNANCE/canonical-runtime-ingress.md)
- [强制失效链映射](/mnt/c/Users/yuyix/Desktop/agent-swarm/agent-swarm-cognition/GOVERNANCE/mandatory-invalidation-mapping.md)
- [分类权威收敛](/mnt/c/Users/yuyix/Desktop/agent-swarm/agent-swarm-cognition/GOVERNANCE/taxonomy-authority-convergence.md)
- [闸门验证的真相分类](/mnt/c/Users/yuyix/Desktop/agent-swarm/agent-swarm-cognition/GOVERNANCE/gate-verified-truth-classification.md)
- [治理路径收敛](/mnt/c/Users/yuyix/Desktop/agent-swarm/agent-swarm-cognition/GOVERNANCE/governance-path-convergence.md)
- [docs/runtime/runtime_contract.md](/mnt/c/Users/yuyix/Desktop/agent-swarm/docs/runtime/runtime_contract.md)
- [docs/runtime/failure_recovery_contract.md](/mnt/c/Users/yuyix/Desktop/agent-swarm/docs/runtime/failure_recovery_contract.md)
- [docs/runtime/replay_state_contract.md](/mnt/c/Users/yuyix/Desktop/agent-swarm/docs/runtime/replay_state_contract.md)
- [docs/runtime/merge_gate_contract.md](/mnt/c/Users/yuyix/Desktop/agent-swarm/docs/runtime/merge_gate_contract.md)
- [docs/runtime/artifact_trust_contract.md](/mnt/c/Users/yuyix/Desktop/agent-swarm/docs/runtime/artifact_trust_contract.md)
- [docs/runtime/supervisor_digest_contract.md](/mnt/c/Users/yuyix/Desktop/agent-swarm/docs/runtime/supervisor_digest_contract.md)
- [reports/runtime/runtime_release_index.yaml](/mnt/c/Users/yuyix/Desktop/agent-swarm/reports/runtime/runtime_release_index.yaml)
- [reports/runtime/parallel_execution_release_reconciliation.md](/mnt/c/Users/yuyix/Desktop/agent-swarm/reports/runtime/parallel_execution_release_reconciliation.md)

## 集成原则

- 运行时真相优先（runtime truth first）
- 认知层是派生物（cognition is derived）
- 先治理后自动化（governance before automation）
- 确定性更新路径（deterministic update paths）
- 导航必须继续保持人工维护（manually curated navigation）
- 集成必须服从既有协议，不另起平行流程
- `runtime_event.type` 是唯一 taxonomy authority

## 运行时事件分类

```yaml
runtime_events:
  - merge_failure
  - replay_failure
  - runtime_contract_change
  - artifact_schema_change
  - reconciliation_update
  - governance_violation
```

## 标准事件映射结构

```yaml
runtime_event:
  type:
  affected_entities:
  affected_flows:
  affected_invariants:
  affected_navigation_maps:
  affected_invalidation_chains:

runtime_change:
  changed_entity:
  changed_flow:
  changed_invariant:
  changed_artifact_edges:

required_cognition_actions:
  - governance_review_artifact
  - governance_review
  - cognition_review_gate
  - drift_review
```

## 六类事件的确定性映射规则

### `merge_failure`

- 先映射受影响不变量、执行流、导航入口与失效链。
- 不得直接写成 note 修改结论。
- 必须先归一化为 `runtime_change`，再通过 [运行时事故映射](/mnt/c/Users/yuyix/Desktop/agent-swarm/agent-swarm-cognition/GOVERNANCE/runtime-incident-mapping.md) 与 [合并失败映射](/mnt/c/Users/yuyix/Desktop/agent-swarm/agent-swarm-cognition/GOVERNANCE/merge-failure-mapping.md) 补充 derived failure view。
- `affected_invalidation_chains` 不得为空；为空时不得结束事件处理。

### `replay_failure`

- 必须锚定 `worker_state.yaml`、`artifact_lineage.yaml`、`recovery_decision.yaml`、`replay_execution_trace.yaml` 或对应契约条目。
- 不得从日志或 closeout 反推。
- 若影响 replay decision、阻断语义或 trusted reuse 解释，`affected_invalidation_chains` 不得为空。

### `runtime_contract_change`

- 指向 `docs/runtime/*.md` 中已发布 contract 的语义变化，而不是任意实现层 diff。
- 变化后必须继续生成 `runtime_change` 与 `required_cognition_updates`。

### `artifact_schema_change`

- 指向工件字段、路径、血缘语义或 trust path 的变化。
- 若 schema 变化影响导航入口或失效链解释，`affected_navigation_maps` 与 `affected_invalidation_chains` 不得为空。

### `reconciliation_update`

- 只用于裁定 truth status 边界。
- 不得单独建立当前执行流、实体职责或治理不变量真相。
- 必须先归一化为 `runtime_change`。
- [发布对齐协议](/mnt/c/Users/yuyix/Desktop/agent-swarm/agent-swarm-cognition/GOVERNANCE/release-alignment-protocol.md) 只提供 derived release view，不构成独立 ingress。

### `governance_violation`

- 仅指既有治理规则被触犯或绕过，例如未分类 truth source、incident bypass、未经过 gate 的认知更新。
- 不得扩写成泛化流程违规目录。
- 必须触发 `governance_review` 与 `cognition_review_gate`，不得口头处理后结束。

## 与现有治理闭环的衔接

运行时事件只负责决定“必须进入哪条 cognition workflow”，固定衔接顺序为：

```text
runtime_event
-> runtime_change / required_cognition_updates
-> governance_review
-> cognition_review_gate
-> cognition_update
-> drift_review
```

衔接规则如下：

- `merge_failure`、`replay_failure`、`governance_violation` 优先进入 [运行时事故映射](/mnt/c/Users/yuyix/Desktop/agent-swarm/agent-swarm-cognition/GOVERNANCE/runtime-incident-mapping.md)，但都不得绕过 `runtime_change`
- `runtime_contract_change`、`artifact_schema_change`、`reconciliation_update` 也必须先归一化为 `runtime_change`，然后再进入 [认知更新协议](/mnt/c/Users/yuyix/Desktop/agent-swarm/agent-swarm-cognition/GOVERNANCE/cognition-update-protocol.md)
- 本文件不重新定义 `note_update_required`、`navigation_update_required` 或 `baseline_review_required`，而是复用 [运行时变更分类](/mnt/c/Users/yuyix/Desktop/agent-swarm/agent-swarm-cognition/GOVERNANCE/runtime-change-classification.md)
- 本文件不授权直接修改 notes，不自动生成关系，也不自动扩写导航
- `incident_type`、`enforcement_hook` 与 review 结论都只能是 derived taxonomy，不得反向定义 ingress

## 日常工程使用

- 修改 `docs/runtime/*.md` 中的 contract 后，若触发 `runtime_contract_change` 或 `artifact_schema_change`，必须生成 `runtime_change` 并进入治理评审。
- 出现 merge gate、auto merge 或 final gate 阻断后，必须先做事件映射与失效链定位，不能只修实现后结束。
- 发布对账文件变化后，必须先复核 [当前基线](/mnt/c/Users/yuyix/Desktop/agent-swarm/agent-swarm-cognition/CURRENT_BASELINE.md) 的 truth classification，再决定 cognition 更新范围。
- 日常 review 若发现 protocol bypass，应按 `governance_violation` 处理，而不是口头提醒后跳过记录。

## 禁止事项

- 禁止把本文件写成新的事故协议
- 禁止引入 semantic graph、AI generated navigation、autonomous relationship generation
- 禁止把 `reconciliation` 写成新的 current truth source
- 禁止把事件映射写成启发式建议清单
- 禁止以“代码已改”或“closeout 已写”代替治理闭环

## 验收规则

- 六类 runtime event 必须固定存在
- `required_cognition_actions` 必须至少包含 `governance_review`、`cognition_review_gate`、`drift_review`
- runtime event 不得绕过既有 governance review 与 review gate
- 不得新增 ontology top-level category
- 不得破坏 deterministic、manually curated navigation 约束
