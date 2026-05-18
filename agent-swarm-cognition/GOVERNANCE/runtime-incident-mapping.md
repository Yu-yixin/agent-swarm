---
tags:
  - 治理
  - 事故映射
  - 失效链
---
# 运行时事故映射

## 目标与边界

本文件定义运行时事故（runtime incident）到认知层影响面的确定性映射规则，用于把已发生的运行时真相变化收束成可追溯的治理导航与后续治理产物，而不是直接修改 cognition notes。

本映射机制只做两件事：

- 运行时真相投影（runtime truth projection）
- 治理导航（governance navigation）

incident mapping 是 derived incident view，不是独立 governance ingress。

本映射机制明确不做：

- 自动知识生成
- 语义图（semantic graph）
- 自主链接（autonomous linking）
- 人工智能生成关系（AI generated relationships）
- 规划器抽象泄漏（planner abstraction leak）
- 从日志或收尾文档反推当前真相

所有事故映射必须同时满足：

- 确定性（deterministic）
- 人工维护（manually curated）
- 只引用规范来源（canonical sources）
- 不新增本体顶层分类
- 不复制基线
- 不把基础层来源当作当前来源

## 规范来源

- [UPDATE_POLICY.md](/mnt/c/Users/yuyix/Desktop/agent-swarm/agent-swarm-cognition/UPDATE_POLICY.md)
- [ONTOLOGY.md](/mnt/c/Users/yuyix/Desktop/agent-swarm/agent-swarm-cognition/ONTOLOGY.md)
- [CURRENT_BASELINE.md](/mnt/c/Users/yuyix/Desktop/agent-swarm/agent-swarm-cognition/CURRENT_BASELINE.md)
- [LANGUAGE_POLICY.md](/mnt/c/Users/yuyix/Desktop/agent-swarm/agent-swarm-cognition/LANGUAGE_POLICY.md)
- [NOTE_CONTRACTS.md](/mnt/c/Users/yuyix/Desktop/agent-swarm/agent-swarm-cognition/NOTE_CONTRACTS.md)
- [认知更新协议](/mnt/c/Users/yuyix/Desktop/agent-swarm/agent-swarm-cognition/GOVERNANCE/cognition-update-protocol.md)
- [治理评审产物](/mnt/c/Users/yuyix/Desktop/agent-swarm/agent-swarm-cognition/GOVERNANCE/governance-review-artifacts.md)
- [认知评审闸门](/mnt/c/Users/yuyix/Desktop/agent-swarm/agent-swarm-cognition/GOVERNANCE/cognition-review-gate.md)
- [工作者校验到最终闸门失效链](/mnt/c/Users/yuyix/Desktop/agent-swarm/agent-swarm-cognition/current-system-structure/05-change-impact/工作者校验到最终闸门失效链.md)
- [失效链索引](/mnt/c/Users/yuyix/Desktop/agent-swarm/agent-swarm-cognition/current-system-structure/失效链索引.md)
- [当前运行时基线](/mnt/c/Users/yuyix/Desktop/agent-swarm/agent-swarm-cognition/current-system-structure/00-baseline/当前运行时基线.md)
- [重放恢复流](/mnt/c/Users/yuyix/Desktop/agent-swarm/agent-swarm-cognition/current-system-structure/02-execution-flows/重放恢复流.md)
- [冻结基线引用不变量](/mnt/c/Users/yuyix/Desktop/agent-swarm/agent-swarm-cognition/current-system-structure/03-governance-invariants/冻结基线引用不变量.md)
- [工作者校验到最终闸门](/mnt/c/Users/yuyix/Desktop/agent-swarm/agent-swarm-cognition/current-system-structure/02-execution-flows/工作者校验到最终闸门.md)
- [docs/runtime/runtime_contract.md](/mnt/c/Users/yuyix/Desktop/agent-swarm/docs/runtime/runtime_contract.md)
- [docs/runtime/failure_recovery_contract.md](/mnt/c/Users/yuyix/Desktop/agent-swarm/docs/runtime/failure_recovery_contract.md)
- [docs/runtime/replay_state_contract.md](/mnt/c/Users/yuyix/Desktop/agent-swarm/docs/runtime/replay_state_contract.md)
- [docs/runtime/merge_gate_contract.md](/mnt/c/Users/yuyix/Desktop/agent-swarm/docs/runtime/merge_gate_contract.md)
- [docs/runtime/supervisor_digest_contract.md](/mnt/c/Users/yuyix/Desktop/agent-swarm/docs/runtime/supervisor_digest_contract.md)

## 必需映射结构

事故映射输出必须至少包含以下结构：

```yaml
incident:
  type:
  runtime_location:
  affected_entities:
  affected_flows:
  affected_invariants:
  affected_invalidation_chains:

runtime_change:
  changed_entity:
  changed_flow:
  changed_invariant:
  changed_artifact_edges:

required_cognition_updates:
  affected_notes:
  affected_navigation_maps:
  affected_invalidation_chains:

governance_review:
  truth_sources_used:
  reconciliation_sources_used:
  cognition_drift_checks:
  review_result:
```

字段约束如下：

- `type` 只能填写本文件定义的事故类型分类
- `runtime_location` 必须定位到明确的规范来源、运行时工件路径、契约字段或当前笔记入口
- `affected_entities` 只能引用现有实体节点，不得临时发明实体
- `affected_flows` 只能引用现有执行流节点，不得把实体和执行流混写
- `affected_invariants` 只能引用现有不变量节点
- `affected_invalidation_chains` 只能指向既有失效链入口或既有影响笔记
- `runtime_change` 与 `required_cognition_updates` 必须由事故映射显式生成，不得留给后续人工猜测
- `governance_review` 必须在事故映射后继续生成，未生成前不得直接修改 cognition notes
- incident path 生成的所有结果都必须折返到 canonical `runtime_change`

## 事故类型分类

### 工作者校验事故

适用范围：

- 工作者校验失败
- `worker-result.json` 缺失或无效
- 必需工作者工件缺失

主要影响面：

- 工作者实体
- 工作者校验到最终闸门执行流
- 工作者校验到最终闸门失效链

### 工件契约事故

适用范围：

- 工件字段变更
- 工件结构（schema）漂移
- 工件血缘缺失或受信任状态不一致

主要影响面：

- 状态工件节点
- 工件总线相关实体
- 受信任提升与下游闸门解释

### 重放恢复事故

适用范围：

- `recovery_decision.yaml` 不一致
- 重放可复用判定失真
- 上游重跑后下游未被阻断或未被失效

主要影响面：

- 重放恢复流
- 冻结基线引用不变量
- 基于重放的失效链解释

### 合并闸门事故

适用范围：

- `merge_gate.yaml` 缺失或无效
- 合并就绪性与持久化状态不一致
- 自动合并前置条件与运行时证据不一致

主要影响面：

- 合并闸门实体
- 工作者校验到最终闸门执行流
- 下游最终闸门解释

### 最终闸门事故

适用范围：

- `final_gate.yaml` 缺失或无效
- 最终闸门绕过反应器摘要
- 清理（cleanup）状态与最终结论不一致

主要影响面：

- 最终闸门执行流
- 工作者校验到最终闸门失效链
- 运行状态与监督器摘要解释

### 基线漂移事故

适用范围：

- `frozen_base_ref` 与当前基线不一致
- 跨基线复用被误判为可重放
- 自动合并跨越基线漂移

主要影响面：

- 当前运行时基线
- 冻结基线引用不变量
- 基线失效链入口

### 发布对账事故

适用范围：

- 规范发布指针冲突
- 发布索引与收尾文档状态不一致
- `current`、`historical`、`superseded`、`reconciliation` 分类失真

主要影响面：

- 当前基线
- 基线相关导航入口
- 依赖当前真相的执行流、实体、不变量笔记

主要规范来源：

- [CURRENT_BASELINE.md](/mnt/c/Users/yuyix/Desktop/agent-swarm/agent-swarm-cognition/CURRENT_BASELINE.md)
- [当前运行时基线](/mnt/c/Users/yuyix/Desktop/agent-swarm/agent-swarm-cognition/current-system-structure/00-baseline/当前运行时基线.md)
- [reports/runtime/runtime_release_index.yaml](/mnt/c/Users/yuyix/Desktop/agent-swarm/reports/runtime/runtime_release_index.yaml)
- [reports/runtime/parallel_execution_release_reconciliation.md](/mnt/c/Users/yuyix/Desktop/agent-swarm/reports/runtime/parallel_execution_release_reconciliation.md)

## 从事故到认知层影响面的确定性映射步骤

1. 先锁定当前真相来源集合。
   只允许从 `CURRENT_BASELINE.md` 显式标记为 `current` 的来源建立当前运行时事实；显式标记为 `reconciliation` 的来源只用于裁定 source status conflict；`historical` 与 `superseded` 只能作为对照，不能直接充当当前事故结论依据。

2. 精确定位 `runtime_location`。
   必须落到具体契约文件、运行时工件、持久化字段、执行路径或当前笔记入口，禁止写成模糊的“某处调度逻辑”或“某个闸门问题”。

3. 归类 `type`。
   只能使用本文件已定义的事故类型；如果一个事故跨越多类，先记录最上游触发类型，再补充次级影响，不得把多个类型混写成新的分类名。

4. 解析 `affected_entities`。
   只从现有 `01-runtime-entities/` 节点中选取直接读取、写入或持有该 `runtime_location` 的实体；如果没有现成实体入口，记录为治理缺口，不能在事故映射阶段自行创造实体。

5. 解析 `affected_flows`。
   只从现有 `02-execution-flows/` 节点中选取实际消费该状态或产出该工件的执行流；不得把实体职责说明误写成执行流。

6. 解析 `affected_invariants`。
   只从现有 `03-governance-invariants/` 节点中选取被该事故直接破坏或需要重新验证的不变量；禁止把“可能有风险”写成新不变量。

7. 解析 `affected_invalidation_chains`。
   只从现有 `05-change-impact/` 笔记或 [失效链索引](/mnt/c/Users/yuyix/Desktop/agent-swarm/agent-swarm-cognition/current-system-structure/失效链索引.md) 中挑选既有入口；如果没有覆盖现成链条，记录“需要人工补建导航入口”，而不是自动扩张关系图。

8. 生成协议输入与治理产物。
   事故映射完成后，必须继续生成 `runtime_change`、`required_cognition_updates` 与 `governance_review`；在三者齐备前，不得进入 cognition note 修改阶段。

9. 记录来源与状态边界。
   每次映射都必须显式写出所用规范来源，以及这些来源属于 `current`、`historical`、`superseded` 或 `reconciliation` 中的哪一类；若使用了 `reconciliation` 来源，必须单独列出 `reconciliation_sources_used`；若来源未在 `CURRENT_BASELINE.md` 中显式分类，则本次映射无效。

## 事故协议封口规则

- incident path 必须依次产出 `incident`、`runtime_change`、`required_cognition_updates` 与 `governance_review`
- incident mapping 不得直接修改 cognition notes
- incident mapping 完成后必须进入 [认知评审闸门](/mnt/c/Users/yuyix/Desktop/agent-swarm/agent-swarm-cognition/GOVERNANCE/cognition-review-gate.md)
- 未通过认知评审闸门的 incident path，不得进入认知更新阶段

## 事故到影响面的确定性映射规则

### 工作者校验或工件事故

映射顺序固定为：

```text
worker-result.json 或 agent_result.yaml
-> 工作者校验结果
-> 工件受信任状态
-> 反应器摘要
-> 合并闸门
-> 最终闸门
```

### 重放恢复或基线漂移事故

映射顺序固定为：

```text
worker_state.yaml 或 recovery_decision.yaml
-> 可复用判定
-> 下游阻断或失效
-> 基线一致性
-> 合并就绪性
-> 最终闸门解释
```

### 发布对账事故

映射顺序固定为：

```text
规范发布指针
-> 当前来源状态
-> 基线导航入口
-> 依赖当前真相的笔记
```

### merge/review failure 的补充封口规则

- 若 incident 对应 `merge_failure` 或等价 review/merge blocking 事故，则 `affected_invalidation_chains` 不得为空。
- 若无法落到既有失效链入口，结论只能是 `驳回`、`需基线复核` 或“治理缺口”。
- 不得以空链关闭 incident path。

## 与失效链的关系

- 事故映射负责找到失效链入口，不负责自动生成新链
- 失效链负责表达传播顺序，不负责补写事故根因
- 一个事故可以命中多条既有链，但必须先标记主链，再标记次链
- 若事故只改变观察结果、不改变传播顺序，则失效链笔记不应被重写
- 若事故改变了 `FAILED_UNTRUSTED`、`BLOCKED_UPSTREAM`、`INVALIDATED`、合并就绪性或最终闸门的传播语义，则必须复核相关失效链

## 基线复核触发条件

出现以下任一情况时，事故映射必须升级为基线复核：

- 当前规范来源指针发生变化
- 发布收尾文档、发布索引、对账状态三者出现状态冲突
- 某条当前认知笔记只能依赖非 `current` 来源或未分类来源才能成立
- 事故表明当前发布语义已经变化，但 `CURRENT_BASELINE.md` 或 [当前运行时基线](/mnt/c/Users/yuyix/Desktop/agent-swarm/agent-swarm-cognition/current-system-structure/00-baseline/当前运行时基线.md) 还未更新
- 失效链或导航入口把基础层来源误当作当前运行时路径
- 为解释事故而出现基线复制、收尾文档复制或从 superseded closeout 反推当前真相的倾向
- 出现未分类 truth source

## 禁止事项

- 禁止把事故映射写成语义知识图
- 禁止自动补齐实体关系、依赖关系或失效关系
- 禁止用人工智能推理替代规范来源引用
- 禁止从长日志、收尾文档摘抄或口头总结重构当前真相
- 禁止新增本体顶层分类
- 禁止混写 `entity + flow`
- 禁止复制基线内容到治理文档中
- 禁止把 `reconciliation`、基础实现参照或 `historical` 状态来源当成当前发布依据
- 禁止把“未来可能演进”写成当前事故事实
- 禁止在缺少 `runtime_change`、`required_cognition_updates` 或 `governance_review` 时直接修改 cognition notes

## 验收规则

- 标题、章节、标签必须为中文，英文术语只能作为首次括号映射或规范字段引用
- 每个事故映射都必须能回指至少一个当前规范运行时来源
- `runtime_location` 必须可定位，不得是抽象描述
- `affected_entities`、`affected_flows`、`affected_invariants`、`affected_invalidation_chains` 必须只引用既有节点或明确写空
- `runtime_change`、`required_cognition_updates` 与 `governance_review` 必须同时存在
- 若涉及失效传播变化，必须显式复核对应失效链
- 若涉及当前来源状态变化，必须显式触发基线复核
- 若使用了 `reconciliation` 来源，必须显式列出并完成状态分类
- 文档不得出现语义记忆（semantic memory）、自主知识生成（autonomous knowledge generation）、规划器驱动认知扩张（planner-driven cognition expansion）之类能力扩张表述
- 文档不得要求自动生成关系，不得引入功能目录（feature catalog）风格扩写

## 通过标准

当一个运行时事故被映射后，以下条件必须同时满足：

- 事故类型可归类
- 运行时位置可追溯
- 影响到的实体、执行流、不变量、失效链可枚举
- 是否需要基线复核有明确结论
- 所有结论都能回指规范来源
- 认知层更新范围保持最小且不突破现有本体边界
