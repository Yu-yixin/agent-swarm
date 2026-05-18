# graph_eligibility 分类准确性报告

## 结果摘要

本次 `automatic-cognition-note-planner-v1` 重新生成的分类报告位于 `reports/cognition/graph_eligibility_report.yaml`。

关键结果：

- `candidate_count`: `116`
- `create_note_count`: `40`
- `plain_source_reference_count`: `55`
- `ignore_count`: `21`
- `needs_human_review_count`: `0`

这里的 `create_note` 语义是“允许保留在 graph-eligible 集合中”，不是“都要新建笔记”。真正进入新增补文计划的对象，仍然需要满足 `existing_note: false`。

## 准确性观察

### 命中的核心正例

自动规划最终保留的待补对象只有 3 个，而且都符合既有 inventory 与人工预期：

- `工作树隔离不变量`
- `确定性失败码不变量`
- `恢复规划器`

这说明分类器没有把现有 note 重复排进新增批次，也没有把已经明确禁止的 `规划器` 拉回待补集合。

### 命中的核心负例

以下家族稳定落入 `plain_source_reference`：

- `src/*`
- `docs/runtime/*`
- `reports/runtime/*`
- `README.md`
- `GOVERNANCE.md`
- `replay_execution_trace.yaml`
- `merge_gate.yaml`
- `supervisor_digest.yaml`

这正是 v1 最关键的安全边界：runtime source 永不 graph 化。

### Ignore 桶的意义

`ignore` 主要吸收三类对象：

- 仅承担契约、审查或 closeout 作用的 cognition documents
- 已被现有 note 覆盖的对象
- 当前治理显式排除的宽泛抽象

这让分类器不会为了“点亮图谱”而生成无效补文任务。

## 残余风险

- 当前 `needs_human_review_count` 为 `0`，说明现有语料和 inventory 已经足够收敛；但如果未来加入更宽泛的新术语，分类器可能需要重新开放 human-review 桶。
- `candidate_concepts.yaml` 仍会记录一部分 support documents 作为候选输入对象；它们在 phase 2 被正确压到 `ignore`，但后续如果想让 phase 1 更纯净，还可以单独收紧输入过滤规则。

## 结论

就当前仓库数据看，分类器已经达到 v1 所需精度：

- 能稳定识别真正的缺失 cognition concepts
- 能稳定挡住 runtime source graph pollution
- 能把“图谱可见但无需新增”的对象留在保留/忽略路径，而不是误入补文批次
