# automatic-cognition-note-planner-v1 架构说明

## 目标

这个 v1 不是自动写笔记器，而是 cognition graph operating system 的 planning layer。它回答四个问题：

- 什么对象应该成为 cognition note
- 什么对象只能保留为 plain source reference
- 什么对象值得优先补齐
- 当前批次最安全的补文顺序是什么

## 共享实现

当前共享实现集中在 `src/swarm_orchestrator/cognition_planner.py`，四个脚本只负责调用共享实现并落盘：

- `scripts/extract_cognition_candidates.py`
- `scripts/classify_graph_eligibility.py`
- `scripts/score_note_priority.py`
- `scripts/plan_note_batches.py`

这样做的原因是：

- 规则只维护一份，避免 agent-swarm 并行实现时出现双份逻辑漂移
- 回归测试可以直接覆盖共享逻辑，再用薄封装测试保护 CLI 行为
- 后续如果进入 v2 authoring，只需要在 batch 输出之后继续扩展，而不必重写前四个阶段

## Pipeline

### Phase 1

`build_candidate_concepts()` 读取 `agent-swarm-cognition/current-system-structure`、`agent-swarm-cognition/GOVERNANCE`、`agent-swarm-cognition/NOTE_CONTRACTS.md`、`agent-swarm-cognition/ONTOLOGY.md`，并吸收 `reports/cognition/missing_note_inventory.yaml` 与 `reports/cognition/non_graph_source_inventory.yaml`。

输出：

- `reports/cognition/candidate_concepts.yaml`
- `reports/cognition/reference_graph_snapshot.json`

### Phase 2

`classify_graph_eligibility()` 对每个候选做确定性四分：

- `create_note`
- `plain_source_reference`
- `ignore`
- `needs_human_review`

硬性禁止先执行，再处理 source family、既有 graph-visible notes、inventory 已明确的 stable cognition concepts。

输出：

- `reports/cognition/graph_eligibility_report.yaml`

### Phase 3

`score_note_priority()` 只对 `create_note` 候选打分，公式固定为：

- `referenced_by_count`: `0.30`
- `governance_importance`: `0.30`
- `graph_centrality`: `0.20`
- `unresolved_impact`: `0.10`
- `ambiguity_penalty`: `-0.10`

非图谱 source 统一降为负分，避免误入批次规划。

输出：

- `reports/cognition/note_priority_scores.yaml`

### Phase 4

`plan_note_batches()` 只选择：

- `classification == create_note`
- `existing_note == false`
- `priority_score >= 0`

并强制应用这些约束：

- 每批最多 `5` 篇
- `semantic_domain_mixing: forbidden`
- `runtime_boundary_crossing: forbidden`
- `governance_validator_required: true`

输出：

- `reports/cognition/auto_note_plan.yaml`

## 当前 v1 结果

- 候选总数：`116`
- 已存在 graph-visible notes：`53`
- 明确 non-graph references：`55`
- 自动待补目标：`3`
- 生成批次：`2`

当前自动选出的待补对象是：

- `工作树隔离不变量`
- `确定性失败码不变量`
- `恢复规划器`

## 边界

这个 v1 明确不做：

- ontology mutation
- graph rewrite
- auto merge generated notes
- runtime repo modification
- planner abstraction leak

尤其是 `src/*`、`docs/runtime/*`、`reports/runtime/*` 与 runtime artifact paths 只能保留为 plain source reference，不得进入认知层图谱。
