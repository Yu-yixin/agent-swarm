# planner-driven-cognition-fill-v1 批执行契约

## 目的

本契约约束 planner-driven cognition fill loop 的执行边界，确保批量补文始终由规划器输出驱动，而不是由人工情绪、临时想法或运行时即兴扩 scope。

## 权威输入

- `reports/cognition/auto_note_plan.yaml` 是唯一权威输入
- `scripts/run_cognition_batch.py` 只允许读取其中声明的 `batches`、`notes` 与批次边界
- planner 输出是 note creation scope 的唯一 source of truth
- 运行时不得追加新 note、重排 note 到新 batch、或绕过既有约束

## 允许的选择

- 允许不带参数执行下一个安全 batch
- 允许通过 `--batch-id` 选择 planner 已声明的 batch 子集
- 允许通过 `--all` 按 planner 当前顺序连续执行直到 batch 清空
- `--batch-id` 只允许缩小范围，不允许引入 plan 外 batch

## 硬停止条件

出现以下任一情况时，wrapper 必须立即停止：

- `reports/cognition/auto_note_plan.yaml` 缺失或结构无效
- `constraints.max_notes_per_batch`、`semantic_domain_mixing`、`runtime_boundary_crossing`、`governance_validator_required` 不满足 planner 合同
- 任一 batch 缺少 `id`、`notes`、`validation_commands`
- 任一 note 在多个 batch 中重复出现
- 传入了 `--note` 这类人工 scope expansion 请求
- 请求的 `--batch-id` 不存在于权威 plan
- 任一 authoring、治理、graph regression 或 replanning 步骤失败
- 检测到 runtime source note、duplicate basename 或 unexpected graph expansion

一旦命中硬停止：

- 当前失败批次后续步骤不再继续
- 本批 newly created notes 必须回滚
- 后续 batch 不得继续
- 必须仍然落盘执行工件，保留拒绝或失败原因

## 闭环顺序

每个成功批次都必须按以下顺序完成：

1. 从 `reports/cognition/auto_note_plan.yaml` 选择下一个 planner-approved batch
2. 只为该 batch 中的 notes 生成 authoring 内容
3. 运行 `agent-swarm-cognition/scripts/validate_unresolved_node_governance.sh`
4. 运行 graph regression checks
5. 更新 inventory / reports
6. 重新运行 planner，生成下一轮 `auto_note_plan.yaml`

也就是说：

- planner -> batch -> validation -> replanning
  必须形成稳定闭环
- every batch must be replanned after completion
- replanned output must replace the previous batch plan as the new authority

## 输出工件

每次运行都必须写出：

- `reports/cognition/batch_execution_log.yaml`
- `reports/cognition/batch_run_result.yaml`

其中：

- `batch_execution_log.yaml` 记录批次选择、created notes、治理校验、graph regression 与 replanning 结果
- `batch_run_result.yaml` 记录最终批次状态、已执行批次数、剩余批次数与失败原因

## 强制规则

- only_planner_selected_notes_can_be_created
- no_manual_scope_expansion
- every_batch_must_be_replanned_after_merge
- planner_output_is_source_of_truth
- runtime_source_never_graphified
- governance_validator_always_passes

## 非目标

本 wrapper 不授权：

- 手工指定 planner 之外的新 note
- 修改 `auto_note_plan.yaml`
- 跳过 planner validation commands
- 直接扩展到 runtime repo modification 或 ontology mutation
