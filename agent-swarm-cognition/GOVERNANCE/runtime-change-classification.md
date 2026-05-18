---
tags:
  - 治理
  - 更新纪律
---
# 运行时变更分类

## 目的

本文件定义：哪些运行时变更需要触发认知层更新，哪些不需要。

本文件只服务于运行时真相优先（runtime truth first）的治理目标，不扩展语义记忆（semantic memory）、自主知识生成（autonomous knowledge generation）、规划器猜测（planner speculation）、自动语义图（semantic graph）、自主链接（autonomous linking）或 AI 生成关系（AI generated relationships）。

认知层是派生投影（cognition is derived），不是独立事实源。任何分类结论都必须从规范来源回指，不得从日志印象、closeout 摘抄或主观理解反推。

## 规范来源

- [UPDATE_POLICY.md](/mnt/c/Users/yuyix/Desktop/agent-swarm/agent-swarm-cognition/UPDATE_POLICY.md)
- [ONTOLOGY.md](/mnt/c/Users/yuyix/Desktop/agent-swarm/agent-swarm-cognition/ONTOLOGY.md)
- [CURRENT_BASELINE.md](/mnt/c/Users/yuyix/Desktop/agent-swarm/agent-swarm-cognition/CURRENT_BASELINE.md)
- [LANGUAGE_POLICY.md](/mnt/c/Users/yuyix/Desktop/agent-swarm/agent-swarm-cognition/LANGUAGE_POLICY.md)
- [NOTE_CONTRACTS.md](/mnt/c/Users/yuyix/Desktop/agent-swarm/agent-swarm-cognition/NOTE_CONTRACTS.md)
- [docs/runtime/runtime_contract.md](/mnt/c/Users/yuyix/Desktop/agent-swarm/docs/runtime/runtime_contract.md)
- [docs/runtime/multi_worker_contract.md](/mnt/c/Users/yuyix/Desktop/agent-swarm/docs/runtime/multi_worker_contract.md)
- [docs/runtime/artifact_trust_contract.md](/mnt/c/Users/yuyix/Desktop/agent-swarm/docs/runtime/artifact_trust_contract.md)
- [docs/runtime/failure_recovery_contract.md](/mnt/c/Users/yuyix/Desktop/agent-swarm/docs/runtime/failure_recovery_contract.md)
- [docs/runtime/replay_state_contract.md](/mnt/c/Users/yuyix/Desktop/agent-swarm/docs/runtime/replay_state_contract.md)
- [docs/runtime/merge_gate_contract.md](/mnt/c/Users/yuyix/Desktop/agent-swarm/docs/runtime/merge_gate_contract.md)

## 分类原则

- 先判定运行时事实边界是否变化，再判定认知层是否需要响应。
- 只允许确定性更新路径（deterministic update paths），不允许先建新 note 再寻找理由。
- 先满足治理约束（governance before automation），再考虑是否存在后续自动化空间。
- 认知更新必须遵守最小更新面，不得把单点变化扩写成新的 feature catalog。
- 不得新增本体顶层分类，不得把实体与执行流混写，不得复制基线，不得把基础层状态写成当前状态。

## 分类结果总表

```yaml
change_classes:
  - no_cognition_update
  - note_update_required
  - navigation_update_required
  - baseline_review_required
```

## 无需认知更新

对应分类标识：

```yaml
change_class: no_cognition_update
```

### 中文定义

运行时实现发生了局部改动，但没有改变已发布运行时的契约边界、受信任传播路径、不变量定义、工件边关系或当前基线判定，因此不需要更新认知层。

### 判定条件

- 变更只影响格式、注释、非结构化日志或等价重构。
- 变更前后，规范来源中的输入输出契约、状态枚举、失败语义、工件字段与依赖顺序都未变化。
- 现有 note 的 canonical source 指针仍然有效，且原有导航目标仍然存在。

### 边界

- 如果日志字段被运行时契约明确消费，则不再属于本类。
- 如果重构同时改变了持久化文件名、工件路径、状态机枚举或闸门判断，则必须升级分类。
- 如果代码未变但规范来源文档已改写为新的行为定义，也不属于本类。

### 典型例子

- 只调整注释与排版。
- 只调整调试日志文本。
- 在不改变 `worker-result.json` 语义的前提下做等价代码整理。

### 禁止误判

- 不得把“代码 diff 很小”误判成无需认知更新。
- 不得把“没有新增文件”误判成无需认知更新。
- 不得把“closeout 没提到变化”误判成无需认知更新。

## 需要笔记更新

对应分类标识：

```yaml
change_class: note_update_required
```

### 中文定义

运行时真相中的局部契约、工件模式、不变量或主对象事实已经变化，但变化尚未改变导航层主链顺序或当前基线分类，因此需要更新受影响 note 的结构化内容。

### 判定条件

- `changed_entity` 为真，且主对象的输入、输出、状态、职责或约束发生变化。
- `changed_invariant` 为真，且已有治理不变量的定义、触发条件或失败含义发生变化。
- `changed_artifact_edges` 为真，但影响仍局限于单个实体 note、工件 note 或不变量 note 可解释的范围。
- 变化可以通过更新最小 note 集合吸收，无需改动导航入口的主顺序。

### 边界

- 如果变化导致信任传播顺序、失效传播顺序或层级入口变化，应升级为“需要导航更新”。
- 如果变化影响当前发布真相、reconciliation 判定或 canonical release 指针，应升级为“需要基线复核”。
- 笔记更新只允许修正既有 subject，不得借机新增顶层分类或混写 entity 与 flow。

### 典型例子

- `docs/runtime/runtime_contract.md` 新增或收紧失败码定义。
- `docs/runtime/artifact_trust_contract.md` 调整 `artifact_lineage.yaml` 中的字段要求。
- `docs/runtime/failure_recovery_contract.md` 改写某个状态转移限制，但没有改变失效链入口。

### 禁止误判

- 不得把单个契约字段变化误写成新的导航地图。
- 不得因为想“解释得更完整”而复制 runtime prose 到 cognition。
- 不得把 foundation 代码路径中的历史实现写成 current note。

## 需要导航更新

对应分类标识：

```yaml
change_class: navigation_update_required
```

### 中文定义

运行时变化已经改变受信任传播、失效传播、层级定位或主入口可达性，因此必须更新导航层，必要时连带更新相关 note 与失效链。

### 判定条件

- `changed_flow` 为真，且执行顺序、依赖顺序、闸门先后或恢复顺序变化。
- `changed_artifact_edges` 为真，且新的上游或下游边改变了 trust path 或 invalidation chain。
- 原有导航目标被删除、重命名、降级或不再代表当前发布路径。
- 现有地图无法继续以人工维护、低重复、确定性的方式表达当前路径。

### 边界

- 导航更新只能重组已有节点与已有关系，不能自动推导新关系。
- 不得把导航层扩写成语义图，不得把索引文档写成实现说明书。
- 如果变化只影响单个 note 的字段，不应扩大到整张地图。

### 典型例子

- `merge_gate` 的判断位置前移或后移，改变“工作者校验到最终闸门”的入口顺序。
- `replay` 失效传播新增强制阻断边，导致原有失效链主链失真。
- 当前层级地图中的主入口不再对应 released runtime。

### 禁止误判

- 不得把链接失效当成排版问题忽略。
- 不得用自动链接补洞代替人工维护导航。
- 不得因为新增一个相关实现文件，就新增一层 ontology category。

## 需要基线复核

对应分类标识：

```yaml
change_class: baseline_review_required
```

### 中文定义

运行时变化已经触及当前发布真相、reconciliation 状态、canonical release 指针或 current 与 foundation 的边界，因此必须先复核基线，再决定哪些认知对象需要更新。

### 判定条件

- canonical release source 发生替换、迁移或降级。
- `CURRENT_BASELINE.md` 所依赖的 released baseline、release index 或 repository-level release pointer 发生变化。
- 某项变化改变了 current、historical、superseded、foundation 的状态分类。
- reconciliation 结论改变，导致旧 closeout 不再可作为当前解释入口。

### 边界

- 基线复核不是自动升级所有 note。
- 复核结论必须先确认“当前真相指向哪里”，再分派 note 或 navigation 更新。
- foundation 代码仍可作为来源存在，但不得因此覆盖 current 的 released truth。

### 典型例子

- `reports/runtime/runtime_release_index.yaml` 指向新的当前发布版本。
- 规范发布文档替换，导致 `CURRENT_BASELINE.md` 的 current source 集合变化。
- reconciliation 把原来的 current closeout 明确降级为 superseded。

### 禁止误判

- 不得把历史 closeout 的补充说明误当成新的 current baseline。
- 不得因为 runtime 代码实现更新，就直接改写 current baseline，而不检查 released truth。
- 不得同时保留两份 current 基线叙述，制造 baseline duplication。

## 分类决策顺序

1. 先核对规范来源是否真的改变了已发布运行时事实。
2. 再回答 [UPDATE_POLICY.md](/mnt/c/Users/yuyix/Desktop/agent-swarm/agent-swarm-cognition/UPDATE_POLICY.md) 中的四个必答问题：`changed_entity`、`changed_flow`、`changed_invariant`、`changed_artifact_edges`。
3. 先判断是否属于“需要基线复核”，再判断是否属于“需要导航更新”。
4. 若以上两类都不成立，再判断是否属于“需要笔记更新”。
5. 只有在契约、路径、不变量、工件边都未变化时，才可归入“无需认知更新”。

## 治理约束

- 所有分类结论必须能回指规范来源，不得依赖 reconstructed truth。
- 所有后续更新必须保持中文标题、中文章节、中文标签。
- 所有导航层必须继续保持人工维护与确定性，不得引入自动关系生成。
- 本文件只定义更新纪律，不授权新增 feature category、memory layer 或 planner layer。
