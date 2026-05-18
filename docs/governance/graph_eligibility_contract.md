# 图谱准入分类契约

## 目的

本契约用于约束 cognition planner v1 的 graph eligibility classifier phase，确保：

- 候选目标会被确定性分类为 `create_note`、`plain_source_reference`、`ignore`、`needs_human_review`
- runtime source / report / artifact family 不会被误升格为 cognition graph node
- 已存在的 graph-visible 治理笔记不会在自动分类中被遗漏
- 分类结果会稳定写入 `reports/cognition/graph_eligibility_report.yaml`

本契约是 phase contract，不替代下游 note authoring contract。

## 规范来源

- `docs/governance/cognition_note_authoring_contract.md`
- `agent-swarm-cognition/GOVERNANCE/未解析节点治理协议.md`
- `reports/cognition/missing_note_inventory.yaml`
- `reports/cognition/non_graph_source_inventory.yaml`
- `src/swarm_orchestrator/cognition_planner.py`

其中：

- 契约文件定义治理边界
- `src/swarm_orchestrator/cognition_planner.py` 中的 `classify_graph_eligibility()` 与 `write_classification_output()` 是当前共享实现

## 既有治理前提

本阶段必须保留以下既有治理前提：

- 只有真正允许出现在图谱中的 cognition subject 才能保持 graph-eligible
- plain source reference 不得因为引用频率高而自动 graph 化
- runtime source、runtime contract、runtime report、runtime artifact path 都属于非图谱输入
- 中文优先、无 unresolved live link、无 source graph pollution 的要求继续有效

## 输入

共享分类器默认读取：

- `reports/cognition/missing_note_inventory.yaml`
- `reports/cognition/non_graph_source_inventory.yaml`
- `agent-swarm-cognition/current-system-structure`
- `agent-swarm-cognition/GOVERNANCE`
- `agent-swarm-cognition/REVIEWS`
- `agent-swarm-cognition/NOTE_CONTRACTS.md`
- `agent-swarm-cognition/ONTOLOGY.md`
- `agent-swarm-cognition/CURRENT_BASELINE.md`
- `docs/governance/cognition_note_authoring_contract.md`

输入既包含 inventory，也包含现有 graph-visible markdown corpus。

## 输出

分类器必须写出：

- `reports/cognition/graph_eligibility_report.yaml`

脚本层必须复用共享实现：

- `classify_graph_eligibility(repo_root)`
- `write_classification_output(repo_root)`

脚本不应复制分类规则，只负责调用共享实现并输出摘要。

## 四类分类语义

```yaml
decisions:
  create_note:
    meaning:
      - 目标允许保留在 graph-eligible 集合中
      - 既可以是已存在 graph-visible note
      - 也可以是后续可进入自动补文规划的候选概念

  plain_source_reference:
    meaning:
      - 目标只能作为 plain source reference
      - 不得进入 cognition graph

  ignore:
    meaning:
      - 目标不进入后续补文批次
      - 典型原因是已被覆盖、明确排除、或只是规划输入文档

  needs_human_review:
    meaning:
      - 当前边界不稳定
      - 自动分类不足以安全决定是否建 note
```

说明：

- 当前共享实现把“已存在且 graph-visible 的治理/实体/流/不变量/工件/影响类 note”归入 `create_note`
- 下游批次规划必须再叠加 `existing_note: false` 过滤，避免把已存在 note 当成“新增补文任务”

## 硬性禁止

以下目标不得被升级为 `create_note`：

- `src/*`
- `reports/runtime/*`
- `replay_execution_trace.yaml`
- `merge_gate.yaml`
- `supervisor_digest.yaml`

当前共享实现还额外硬禁：

- `auto_merge_result.yaml`

命中后必须保持为 `plain_source_reference`。

## 共享实现规则口径

共享实现当前采用以下收敛逻辑：

### Plain Source Reference

以下任一命中，归类为 `plain_source_reference`：

- 命中 runtime source prefix，例如 `src/`
- 命中 runtime contract prefix，例如 `docs/runtime/`
- 命中 runtime report prefix，例如 `reports/runtime/`
- 命中仓库级 source pointer，例如 `README.md`、`GOVERNANCE.md`
- 命中 `.yaml` / `.yml` artifact name，并被识别为 runtime artifact path
- 命中硬性禁止列表

### Preserve Existing Governance Notes

若目标已存在，且其推断类别属于以下 graph-visible 类别之一，应保持为 `create_note`：

- `governance`
- `entity`
- `flow`
- `invariant`
- `artifact`
- `impact`
- `baseline`

这条规则用于保留现有治理笔记与图谱可见节点，不允许自动分类把它们降级丢失。

### Inventory-Driven Create Note

以下 inventory category 允许直接进入 `create_note`：

- `governance_concept`
- `runtime_cognition_abstraction`
- `architecture_cognition`
- `canonical_workflow_cognition`

### Ignore

以下目标应归类为 `ignore`：

- `excluded_planner_abstraction`
- `covered_by_existing_note`
- `review`
- `cognition_document`
- 低信息密度、低置信度且引用窄的临时引用

### Human Review

以下情形应归类为 `needs_human_review`：

- 概念边界仍不稳定
- 共享实现无法从类别、置信度、引用面中安全推断
- 自动规则无法证明该目标值得成为稳定认知节点

## 验证要求

报告至少必须给出以下验证结论：

```yaml
verification:
  required:
    - no_runtime_source_classified_create_note
    - all_existing_governance_notes_preserved
    - classification_is_deterministic
```

解释：

- `no_runtime_source_classified_create_note`
  表示 runtime source / report / artifact family 没有被误升级
- `all_existing_governance_notes_preserved`
  表示现有 graph-visible 治理笔记没有在分类阶段丢失
- `classification_is_deterministic`
  表示相同输入重复执行时，分类规则不依赖随机性

## 完成定义

graph eligibility classifier phase 只有在以下条件全部满足时，才算完成：

- 契约文档已明确四类分类、硬性禁止与验证口径
- `scripts/classify_graph_eligibility.py` 只作为共享实现薄封装存在
- 共享实现可直接写出 `reports/cognition/graph_eligibility_report.yaml`
- `src/*`、`reports/runtime/*`、`replay_execution_trace.yaml`、`merge_gate.yaml`、`supervisor_digest.yaml` 不会进入 `create_note`
- 已存在 graph-visible 治理笔记会被保留
