# 缺失认知节点补齐优先级矩阵

## 盘点结论

- 当前 live unresolved internal Markdown link 数量为 `0`。
- 本次盘点不是在“追杀现存 broken link”，而是在 ontology、governance 与 current-system-structure 之间找出真正应该存在但尚未稳定建模的 cognition node。
- 本分支已经补齐 3 个高置信度状态工件：`最终闸门`、`工作者状态`、`恢复决策`。
- 后续补文应继续遵守“小批次、每批不超过 5 篇、每批后必须跑治理校验”的策略。

## Priority Matrix

| Priority | Target | Category | 当前状态 | Why |
| --- | --- | --- | --- | --- |
| P0 | 最终闸门 | runtime_cognition_abstraction | 已补齐 | trust path 终点工件，之前属于 broken navigation risk |
| P0 | 工作者状态 | runtime_cognition_abstraction | 已补齐 | replay / merge gate / lineage 共同输入 |
| P0 | 恢复决策 | canonical_workflow_cognition | 已补齐 | failure recovery 权威输入 |
| P0 | 工作者 | runtime_cognition_abstraction | 已补齐 | ontology 明确允许，且是调度、校验、状态、合并的共同主语 |
| P1 | 反应器 | architecture_cognition | 已补齐 | 高引用、位于 final gate 上游，现在已有独立 note |
| P1 | 仅可信工件不变量 | governance_concept | 已补齐 | 直接约束 replay reuse 与 trust boundary，现在已有独立 invariant note |
| P2 | 工作树隔离不变量 | governance_concept | 待补 | current/foundation 边界都依赖该约束 |
| P2 | 确定性失败码不变量 | governance_concept | 待补 | final gate 与失效链都依赖 deterministic failure semantics |
| P2 | 恢复规划器 | architecture_cognition | 待补 | released recovery path 的局部权威，但引用面尚窄 |
| P3 | 规划器 | excluded_planner_abstraction | 禁止补 | 当前治理明确要求避免 planner abstraction leak |
| P3 | 最终闸门流 | covered_by_existing_note | 不需补 | 已由《工作者校验到最终闸门》覆盖 |

## Batch Recommendation

### Batch 01

- 工作者
- 反应器
- 仅可信工件不变量

状态：

- 已完成

### Batch 02

- 工作树隔离不变量
- 确定性失败码不变量

### Batch 03

- 恢复规划器

理由：

- 这些对象都属于现有 ontology category。
- 都不是 runtime source / contract source / release artifact。
- 都已被 current-system-structure 或 governance 反复提到。
- 可以在不改 navigation 结构的前提下补成高质量 note。

### 暂缓项

- 规划器
- 任何 `src/*`、`docs/runtime/*`、`reports/runtime/*` 家族目标

理由：

- 要么 subject 边界过宽，容易生成低信息密度 note。
- 要么本质上是 source reference，不应 graph 化。

## Batch Acceptance

- 每批新增 note 不超过 `5`
- 每批后运行 `agent-swarm-cognition/scripts/validate_unresolved_node_governance.sh`
- 每批后复查 duplicate basename
- 每批后确认没有新增 external Markdown links
- 每批后确认没有把 source reference 升格为 graph node
- Phase 2/4 的 lint 口径应优先使用 heading-driven / 契约驱动检查，而不是要求现有 corpus 字面出现 `canonical_sources` 之类 key 名
