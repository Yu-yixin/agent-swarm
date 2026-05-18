---
tags:
  - 治理
  - 更新协议
---
# 认知更新协议

## 目的

本文件定义从运行时变化到认知更新的确定性执行协议，用于确保认知层始终是运行时真相的派生投影，而不是脱离发布真相的二次叙述。

协议执行必须同时满足四条主原则：

- 运行时真相优先（runtime truth first）
- 认知层是派生物（cognition is derived）
- 确定性更新路径（deterministic update paths）
- 先治理后自动化（governance before automation）

本协议同样明确排除语义记忆（semantic memory）、自主知识生成（autonomous knowledge generation）、规划器猜测（planner speculation）、自动语义图（semantic graph）、自主链接（autonomous linking）与 AI 生成关系（AI generated relationships）。

## 规范来源

- [UPDATE_POLICY.md](/mnt/c/Users/yuyix/Desktop/agent-swarm/agent-swarm-cognition/UPDATE_POLICY.md)
- [ONTOLOGY.md](/mnt/c/Users/yuyix/Desktop/agent-swarm/agent-swarm-cognition/ONTOLOGY.md)
- [CURRENT_BASELINE.md](/mnt/c/Users/yuyix/Desktop/agent-swarm/agent-swarm-cognition/CURRENT_BASELINE.md)
- [LANGUAGE_POLICY.md](/mnt/c/Users/yuyix/Desktop/agent-swarm/agent-swarm-cognition/LANGUAGE_POLICY.md)
- [NOTE_CONTRACTS.md](/mnt/c/Users/yuyix/Desktop/agent-swarm/agent-swarm-cognition/NOTE_CONTRACTS.md)
- [运行时变更分类](/mnt/c/Users/yuyix/Desktop/agent-swarm/agent-swarm-cognition/GOVERNANCE/runtime-change-classification.md)
- [认知失真检测](/mnt/c/Users/yuyix/Desktop/agent-swarm/agent-swarm-cognition/GOVERNANCE/cognition-drift-detection.md)
- [运行时事故映射](/mnt/c/Users/yuyix/Desktop/agent-swarm/agent-swarm-cognition/GOVERNANCE/runtime-incident-mapping.md)
- [治理评审产物](/mnt/c/Users/yuyix/Desktop/agent-swarm/agent-swarm-cognition/GOVERNANCE/governance-review-artifacts.md)
- [认知评审闸门](/mnt/c/Users/yuyix/Desktop/agent-swarm/agent-swarm-cognition/GOVERNANCE/cognition-review-gate.md)
- [规范运行时入口](/mnt/c/Users/yuyix/Desktop/agent-swarm/agent-swarm-cognition/GOVERNANCE/canonical-runtime-ingress.md)
- [强制失效链映射](/mnt/c/Users/yuyix/Desktop/agent-swarm/agent-swarm-cognition/GOVERNANCE/mandatory-invalidation-mapping.md)
- [分类权威收敛](/mnt/c/Users/yuyix/Desktop/agent-swarm/agent-swarm-cognition/GOVERNANCE/taxonomy-authority-convergence.md)
- [闸门验证的真相分类](/mnt/c/Users/yuyix/Desktop/agent-swarm/agent-swarm-cognition/GOVERNANCE/gate-verified-truth-classification.md)
- [治理路径收敛](/mnt/c/Users/yuyix/Desktop/agent-swarm/agent-swarm-cognition/GOVERNANCE/governance-path-convergence.md)
- [docs/runtime/runtime_contract.md](/mnt/c/Users/yuyix/Desktop/agent-swarm/docs/runtime/runtime_contract.md)
- [docs/runtime/failure_recovery_contract.md](/mnt/c/Users/yuyix/Desktop/agent-swarm/docs/runtime/failure_recovery_contract.md)
- [docs/runtime/replay_state_contract.md](/mnt/c/Users/yuyix/Desktop/agent-swarm/docs/runtime/replay_state_contract.md)
- [docs/runtime/merge_gate_contract.md](/mnt/c/Users/yuyix/Desktop/agent-swarm/docs/runtime/merge_gate_contract.md)
- [当前系统结构](/mnt/c/Users/yuyix/Desktop/agent-swarm/agent-swarm-cognition/current-system-structure/当前系统结构.md)
- [运行时信任地图](/mnt/c/Users/yuyix/Desktop/agent-swarm/agent-swarm-cognition/current-system-structure/运行时信任地图.md)
- [失效链索引](/mnt/c/Users/yuyix/Desktop/agent-swarm/agent-swarm-cognition/current-system-structure/失效链索引.md)

## 输入结构

`runtime_change` 是唯一 canonical governance ingress。所有 runtime-driven update，不论其上游来自 runtime event、incident、merge failure、release/reconciliation 还是 enforcement hook，都必须先归一化为同一份 `runtime_change` 结构，再继续后续治理流程。

每次更新评估都必须先填写同一份结构化输入，不允许跳题：

```yaml
runtime_change:
  changed_entity:
  changed_flow:
  changed_invariant:
  changed_artifact_edges:

required_cognition_updates:
  affected_notes:
  affected_navigation_maps:
  affected_invalidation_chains:
```

## 生命周期

认知治理生命周期固定为：

```text
runtime_change
-> governance_review_artifact
-> cognition_review_gate
-> cognition_update
-> drift_review
```

在进入 `cognition_update` 之前，`governance_review` 必须已经生成且通过认知评审闸门（cognition review gate）。

其他治理文档只能生成、补充、阻断或验证这条生命周期，不得替代它。

## 输入字段解释

### 运行时变化字段

- `changed_entity`
  - 主对象是否改变了职责、输入输出、状态、失败码、持久化路径或契约边界。
- `changed_flow`
  - 执行顺序、阻断顺序、闸门顺序、重放顺序或恢复顺序是否变化。
- `changed_invariant`
  - 干净仓库、冻结基线、受信任工件、确定性失败语义等不变量是否变化。
- `changed_artifact_edges`
  - 工件生产者、上游依赖、复用资格、失效传播边或 trust path 是否变化。

### 认知更新字段

- `affected_notes`
  - 需要改写内容的实体、执行流、不变量、工件或基线 note。
- `affected_navigation_maps`
  - 需要更新的导航入口，例如信任地图、层级地图、失效链索引。
- `affected_invalidation_chains`
  - 需要复查或重写的失效链主链与影响传播 note。

## 真相来源分类规则

- 所有用于建立当前运行时事实的来源，都必须先在 [CURRENT_BASELINE.md](/mnt/c/Users/yuyix/Desktop/agent-swarm/agent-swarm-cognition/CURRENT_BASELINE.md) 中获得显式 `truth_status`。
- 允许的 `truth_status` 只有：`current`、`historical`、`superseded`、`reconciliation`。
- `reconciliation` 来源只用于裁定来源状态冲突，不得单独建立当前执行流、实体职责或治理不变量语义。
- 基础实现参照可以存在，但它们不是 `truth_status`，也不得被写成当前发布真相。

## 治理评审产物要求

每次认知更新在完成 `runtime_change` 与 `required_cognition_updates` 之后，都必须继续生成一份标准治理评审产物（governance review artifact）。

该产物的标准结构由 [治理评审产物](/mnt/c/Users/yuyix/Desktop/agent-swarm/agent-swarm-cognition/GOVERNANCE/governance-review-artifacts.md) 定义，至少必须记录：

- 本次使用了哪些 truth sources
- 是否使用了 reconciliation sources
- 六类认知失真检查的结论
- 本次评审结论是通过、驳回还是需基线复核

没有 `governance_review`，本次更新不得进入 note 修改阶段。

## 确定性执行步骤

1. 从规范来源定位变化，不从代码 diff 大小、日志印象或 closeout 摘抄开始。
2. 先确认变化涉及 `current` 来源、`reconciliation` 来源，还是仅属于基础实现参照；如果当前真相边界不清，立即转入基线复核，不继续写 note。
3. 填写 `runtime_change` 四个字段，四项都必须显式回答，禁止留空后凭感觉扩写。
4. 依据 [运行时变更分类](/mnt/c/Users/yuyix/Desktop/agent-swarm/agent-swarm-cognition/GOVERNANCE/runtime-change-classification.md) 判定所属类别。
5. 生成 `required_cognition_updates`，只列出直接受影响对象，不预先扩散到全目录。
6. 生成 `governance_review`，记录 `truth_sources_used`、`reconciliation_sources_used`、`cognition_drift_checks` 与 `review_result`。
7. 进入 [认知评审闸门](/mnt/c/Users/yuyix/Desktop/agent-swarm/agent-swarm-cognition/GOVERNANCE/cognition-review-gate.md)，未通过则不得修改任何 cognition notes。
8. 若本次属于 `reconciliation_change`，则必须先完成 `CURRENT_BASELINE` 与 truth classification 更新，并记录 `governance_review_verification`，再进入 gate；其他更新继续先更新 canonical source 指针与状态分类，再更新 note 内容，再更新导航层与失效链。
9. 每完成一个对象，都要核对其 `node_kind`、`status`、`canonical_sources` 与主对象边界是否仍然符合 [NOTE_CONTRACTS.md](/mnt/c/Users/yuyix/Desktop/agent-swarm/agent-swarm-cognition/NOTE_CONTRACTS.md)。
10. 更新完成后执行 drift review，确认没有引入 ontology 漂移、导航重复或语言违规。

## 最小更新面原则

- 只更新能吸收本次变化的最小 note 集合。
- 优先修改现有 note，不因为局部变化新增平行 note。
- 优先修正规范来源指针、状态分类和结构字段，不复制新的 runtime prose。
- 如果单个实体变化没有改变导航顺序，就不要重写导航地图。
- 如果单条失效链变化没有改变基线分类，就不要改写 `CURRENT_BASELINE.md`。

## 更新分派规则

### 仅更新笔记的条件

- `changed_entity=true` 或 `changed_invariant=true`
- `changed_flow=false`
- 当前导航目标仍有效
- `current` 来源与基础实现参照的边界未变化

此时：

```yaml
required_cognition_updates:
  affected_notes:
    - 直接承载该事实的主 note
  affected_navigation_maps: []
  affected_invalidation_chains: []
```

### 需要更新导航的条件

- `changed_flow=true`
- 或 `changed_artifact_edges=true` 且影响到 trust path
- 或现有导航入口已无法准确指向 current runtime path

此时：

```yaml
required_cognition_updates:
  affected_notes:
    - 被导航顺序变化直接影响的主 note
  affected_navigation_maps:
    - 受影响的导航入口
  affected_invalidation_chains:
    - 与传播路径直接相关的主链
```

### 需要基线复核的条件

- 当前发布真相来源变化
- `reconciliation` 改写 `current`、`historical`、`superseded` 的状态边界
- 使用了未分类 truth source
- canonical release pointer 变化

此时规则：

- 先确认 current source 集合。
- 再确认是否存在 `reconciliation` 来源参与状态裁定。
- 再确认哪些 note 仍可保留 `current`。
- 最后才分派 note、navigation 与 invalidation chain 更新。

## 事故路径封口规则

若本次更新由 runtime incident 触发，则必须遵守以下封口顺序：

1. 先完成 [运行时事故映射](/mnt/c/Users/yuyix/Desktop/agent-swarm/agent-swarm-cognition/GOVERNANCE/runtime-incident-mapping.md) 的 `incident` 结构。
2. 再生成 `runtime_change`。
3. 再生成 `required_cognition_updates`。
4. 再生成 `governance_review`。
5. 再进入认知评审闸门。

incident path 不得直接修改 cognition notes，不得跳过 `governance_review`，也不得把 incident 结论直接写成最终 note 内容。

incident path 只是 derived path，不是独立 ingress。

## 追溯规则

- 每条新增或改写事实都必须能回指到至少一个规范来源。
- 每个受影响对象都必须说明它响应的是哪一个 `runtime_change` 字段。
- 导航层只允许索引已有节点与已有关系，不得生成推断式关系。
- 失效链只能表达已存在的失效传播，不得补写“可能将来会有”的 planner 语义。
- 不得把基础实现参照中的说明抄写成 current runtime truth。

## 验收规则

### 结构验收

- 未新增 ontology 顶层分类。
- 未出现 entity 与 flow 混写。
- 未出现 baseline duplication。
- 未把基础实现参照写成 current。

### 语言验收

- 标题、章节、标签全部使用中文。
- 英文术语只在首次出现时作为括号映射。
- 未出现英文主标题、英文章节名或英文标签。

### 运行时真相验收

- 每个变化判断都能追溯到规范来源。
- 未使用 reconstructed truth。
- 未复制 closeout 作为主内容。
- 未引入与发布真相无关的学习性、哲学性或规划性表述。

### 禁止项验收

- 不得引入语义记忆、自动语义图、自主链接或 AI 生成关系。
- 不得引入规划器猜测或自主知识生成。
- 不得把治理文档扩写为 feature catalog。
- 不得跳过 `governance_review` 或认知评审闸门。
- 不得使用未分类的 `reconciliation` 来源。
- 不得使用 `release_change`、`incident`、`merge_failure` 或 `enforcement_hook` 替代 `runtime_change` 作为 ingress。

## 失败处理

如果在任一步骤无法明确回答 `changed_entity`、`changed_flow`、`changed_invariant` 或 `changed_artifact_edges`，则本次更新不得继续落入 note 编写阶段，而应回到规范来源定位事实差异。

如果 `governance_review` 缺失、认知评审闸门未通过、基线状态不清、导航目标失效或 canonical source 无法回指，则更新结果视为未通过验收。
