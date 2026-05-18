---
tags:
  - 治理
  - 合并失败
  - 失效链
aliases:
  - 合并失败映射
---
# 合并失败映射

## 目标与边界

本文件定义 merge/review failure 到失效链（invalidation chain）与认知工作流的确定性映射规则。

本文件只做：

- merge/review failure 到 violated invariants 的映射
- merge/review failure 到 invalidation chain 的映射
- merge/review failure 到 cognition workflow 的分派

本文件中的 `merge_failure` 只是 derived failure view，不是独立治理入口。所有 merge/review failure 都必须先折返到 canonical `runtime_change`。

本文件不做：

- semantic graph
- AI generated navigation
- autonomous relationship generation
- planner abstraction leak

## 规范来源

- [合并闸门契约（merge_gate_contract.md）](/mnt/c/Users/yuyix/Desktop/agent-swarm/docs/runtime/merge_gate_contract.md)
- [失败恢复契约（failure_recovery_contract.md）](/mnt/c/Users/yuyix/Desktop/agent-swarm/docs/runtime/failure_recovery_contract.md)
- [认知更新协议](/mnt/c/Users/yuyix/Desktop/agent-swarm/agent-swarm-cognition/GOVERNANCE/cognition-update-protocol.md)
- [治理评审产物](/mnt/c/Users/yuyix/Desktop/agent-swarm/agent-swarm-cognition/GOVERNANCE/governance-review-artifacts.md)
- [认知评审闸门](/mnt/c/Users/yuyix/Desktop/agent-swarm/agent-swarm-cognition/GOVERNANCE/cognition-review-gate.md)
- [规范运行时入口](/mnt/c/Users/yuyix/Desktop/agent-swarm/agent-swarm-cognition/GOVERNANCE/canonical-runtime-ingress.md)
- [强制失效链映射](/mnt/c/Users/yuyix/Desktop/agent-swarm/agent-swarm-cognition/GOVERNANCE/mandatory-invalidation-mapping.md)
- [运行时事故映射](/mnt/c/Users/yuyix/Desktop/agent-swarm/agent-swarm-cognition/GOVERNANCE/runtime-incident-mapping.md)
- [工作者校验到最终闸门失效链](/mnt/c/Users/yuyix/Desktop/agent-swarm/agent-swarm-cognition/current-system-structure/05-change-impact/工作者校验到最终闸门失效链.md)
- [失效链索引](/mnt/c/Users/yuyix/Desktop/agent-swarm/agent-swarm-cognition/current-system-structure/失效链索引.md)
- [工作者校验到最终闸门](/mnt/c/Users/yuyix/Desktop/agent-swarm/agent-swarm-cognition/current-system-structure/02-execution-flows/工作者校验到最终闸门.md)
- [合并闸门](/mnt/c/Users/yuyix/Desktop/agent-swarm/agent-swarm-cognition/current-system-structure/01-runtime-entities/合并闸门.md)
- [冻结基线引用不变量](/mnt/c/Users/yuyix/Desktop/agent-swarm/agent-swarm-cognition/current-system-structure/03-governance-invariants/冻结基线引用不变量.md)
- [当前基线](/mnt/c/Users/yuyix/Desktop/agent-swarm/agent-swarm-cognition/CURRENT_BASELINE.md)

## 必需映射结构

```yaml
merge_failure:
  runtime_location:
  violated_invariants:
  affected_entities:
  affected_flows:
  invalidation_chain:
  required_cognition_updates:
    affected_notes:
    affected_navigation_maps:
    affected_invalidation_chains:
```

## 合并失败分类

- `工作者校验证据失败`
- `合并就绪性判定失败`
- `自动合并执行失败`
- `基线漂移阻断失败`
- `恢复复用冲突失败`

## 合并失败到失效链的确定性映射规则

1. 先定位 `runtime_location`。
   只允许从 `merge_gate.yaml`、`auto_merge_result.yaml`、`worker_state.yaml`、`recovery_decision.yaml`、`final_gate.yaml` 或对应 contract 条目开始。

2. 再提取 `violated_invariants`。
   只能引用现有不变量，至少包括以下候选：
   - 失败或阻断工作者不得 merge-ready
   - 缺失校验报告不得 merge-ready
   - 缺失提交元数据不得 merge-ready
   - merge readiness 必须在 cleanup verification 之后评估
   - auto-merge 不得跨越 frozen base ref 漂移
   - replay 不得复用 untrusted artifact

3. 再选择 `invalidation_chain`。
   固定优先级如下：
   - 校验报告缺失、worker blocked、commit metadata 缺失、`merge_gate.ready=false`
     - 默认映射到 [工作者校验到最终闸门失效链](/mnt/c/Users/yuyix/Desktop/agent-swarm/agent-swarm-cognition/current-system-structure/05-change-impact/工作者校验到最终闸门失效链.md)
   - `frozen_base_ref` 漂移、current base branch mismatch
     - 映射到基线相关失效链入口，并联动合并闸门
   - `recovery_decision` 与 merge readiness 冲突
     - 映射到 replay/recovery 相关失效链，并复核 merge gate
   - cherry-pick failure 或 `auto_merge_result` blocking
     - 优先映射到合并闸门链；若根因来自上游 untrusted state，再回溯到工作者校验链

4. 再填写 `affected_entities` 与 `affected_flows`。
   建议只从现有节点中选：
   - 工作者
   - 合并闸门
   - 最终闸门
   - 反应器摘要
   - 运行状态 / 恢复决策相关节点

## 合并失败到认知更新的分派规则

- 每个 merge failure 必须同时映射出且不得为空：
  - `violated_invariants`
  - `invalidation_chain`
  - `required_cognition_updates.affected_navigation_maps`
- 每个 merge failure 还必须映射出非空的 `required_cognition_updates.affected_invalidation_chains`
- 上述 `violated_invariants` 还必须在后续 `governance_review.affected_invariants` 中被显式承接，供 review gate 验证。
- 不允许把 merge failure 直接写成 note 修改结论。
- 必须继续生成 `required_cognition_updates`，并进入既有 `governance_review -> cognition_review_gate -> drift_review` 生命周期。
- 若 merge failure 改变了 gate 语义、失效传播顺序、基线状态边界或 trust propagation 解释，则 `affected_navigation_maps` 不得为空。
- 若 merge/review failure 无法映射到既有失效链入口，则结论只能是 `驳回`、`需基线复核` 或“治理缺口”，不得以空列表关闭。

## 何时必须进入治理动作

### `governance_review`

- 只要 merge failure 触及 invariant、trust propagation、gate semantics、baseline classification 或 navigation target，就必须进入。

### `cognition_review_gate`

- 只要 `required_cognition_updates` 非空，或本次判断使用了 `reconciliation/current` truth classification，就必须进入。

### `drift_review`

- 只要完成了任何 note、navigation 或 invalidation chain 更新，就必须执行。
- 尤其是链顺序、入口、主 note 指针变化时，`drift_review` 不得跳过。

## 导航与本体约束

- `invalidation_chain` 只能指向现有主链入口，不得新建语义链
- `affected_navigation_maps` 只能引用既有导航入口，例如失效链索引、信任地图、层级入口或其他既有导航 note
- 不得新增 ontology top-level category
- 不得混写 `entity + flow`
- 不得把 `foundation` note status 写成 truth status

## 闸门强制验证要求

- `cognition_review_gate` 必须显式验证：
  - `invalidation_chain_exists`
  - `affected_invariants_exist`
  - `affected_navigation_maps_exist`
- 上述任一未通过，本次 merge/review failure 不得 closed

## 禁止事项与验收规则

### 禁止事项

- 禁止从日志、closeout 或 stdout 反推事故结论
- 禁止把 merge failure 扩写成通用 review catalog
- 禁止复制失效链正文或索引正文
- 禁止绕过 `governance_review`、`cognition_review_gate`、`drift_review`

### 验收规则

- `merge_failure` 结构必须完整
- `violated_invariants` 必须引用现有不变量
- `invalidation_chain` 必须映射到既有链入口
- `required_cognition_updates.affected_navigation_maps` 必须显式填写
- 不得引入 semantic features 或 planner leakage
