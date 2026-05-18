# Graph Convergence Report

## 收敛轨迹

`planner_replanning_history.yaml` 显示本次 planner-driven fill 形成了清晰的单调收敛路径：

- 批前：`remaining_targets = 3`
- Batch 01 后：`remaining_targets = 1`
- Batch 02 后：`remaining_targets = 0`

对应的 dark node 计数也同步下降：

- 批前：`3`
- Batch 01 后：`1`
- Batch 02 后：`0`

这说明当前 planner 没有进入无限 rebatching，也没有出现“补完一批又重新制造更多未解析对象”的反弹。

## 图谱增长

最后一轮 graph regression 工件显示：

- `graph_node_delta: 1`
- `graph_edge_delta: 21`
- `dark_node_delta: -1`
- `graph_density_change: 0.1468`

并且三项关键检查全部通过：

- `no_runtime_graph_pollution: YES`
- `graph_delta_is_explainable: YES`
- `graph_density_growth_is_controlled: YES`

这里的增长是受解释的：最后新增的 graph node 是 `恢复规划器`，没有出现 runtime source node、duplicate concept 或 orphan navigation target。

## 结论

从当前收敛数据看，这个系统已经具备 v1 级别的长期运行条件：

- planner output 会收敛，而不是无限扩张
- unresolved/dark node 数量会单调下降
- runtime source family 不会被重新提升为 graph-eligible
- graph 增长被 validator 与 regression gate 共同约束
