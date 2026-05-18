# cognition governance 回归报告

## 执行命令

本次 closeout 直接执行了以下回归：

- `python3 scripts/extract_cognition_candidates.py`
- `python3 scripts/classify_graph_eligibility.py`
- `python3 scripts/score_note_priority.py`
- `python3 scripts/plan_note_batches.py`
- `bash agent-swarm-cognition/scripts/validate_unresolved_node_governance.sh`
- `PYTHONPATH=src python3 -m unittest tests.test_cognition_candidate_extraction tests.test_graph_eligibility_classifier tests.test_cognition_priority_and_batches tests.test_cognition_planner_pipeline tests.test_planner_contract tests.test_planner_executor_integration tests.test_planner_parallelism tests.test_final_gate_dag_validation -v`

## 结果

- unresolved node governance validator：`PASS`
- cognition planner wrapper tests：`PASS`
- cognition planner pipeline tests：`PASS`
- existing planner contract / executor integration / parallelism / final gate DAG tests：`PASS`

本次执行没有引入：

- bare wikilink
- vault 外部 Markdown link
- 缺失的内部 Markdown 目标
- duplicate basename

## 安全结论

本次 v1 满足以下硬约束：

- runtime source 没有被分类为 `create_note`
- governance validator 继续通过
- 自动批次没有超过 `5` 篇
- 自动批次没有选入 runtime source family
- `规划器` 仍保持在排除路径，没有污染认知层

## 待补清单

当前自动规划只保留 2 个安全批次：

- `batch-01`: `工作树隔离不变量`、`确定性失败码不变量`
- `batch-02`: `恢复规划器`

这意味着当前 v1 已经把“缺什么、先写什么、哪些绝对不能 graph 化”收敛成可执行输出，后续是否进入实际 note authoring，可以在保持相同治理闸门的前提下继续推进。
