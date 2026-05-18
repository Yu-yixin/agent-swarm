---
tags:
  - 治理
  - 失真检测
---
# 认知失真检测

## 目标

本文件定义 `agent-swarm-cognition` 的认知失真检测（cognition drift detection）纪律，用于判断当前认知层是否已经偏离规范运行时来源（canonical runtime sources）。

这里的认知层只是运行时真相投影（runtime truth projection），不是语义记忆系统（semantic memory system），也不是自主推理引擎（autonomous reasoning engine）。检测目标不是生成新知识，而是确定性地发现“现有认知投影是否已经失真”。

## 适用范围

- `agent-swarm-cognition/current-system-structure/`
- `agent-swarm-cognition/CURRENT_BASELINE.md`
- `agent-swarm-cognition/UPDATE_POLICY.md`
- `agent-swarm-cognition/NOTE_CONTRACTS.md`
- `agent-swarm-cognition/ONTOLOGY.md`
- 后续 `agent-swarm-cognition/GOVERNANCE/` 下与更新纪律直接相关的治理文档

## 规范来源

- [agent-swarm-cognition/ONTOLOGY.md](/mnt/c/Users/yuyix/Desktop/agent-swarm/agent-swarm-cognition/ONTOLOGY.md)
- [agent-swarm-cognition/UPDATE_POLICY.md](/mnt/c/Users/yuyix/Desktop/agent-swarm/agent-swarm-cognition/UPDATE_POLICY.md)
- [agent-swarm-cognition/LANGUAGE_POLICY.md](/mnt/c/Users/yuyix/Desktop/agent-swarm/agent-swarm-cognition/LANGUAGE_POLICY.md)
- [agent-swarm-cognition/NOTE_CONTRACTS.md](/mnt/c/Users/yuyix/Desktop/agent-swarm/agent-swarm-cognition/NOTE_CONTRACTS.md)
- [agent-swarm-cognition/CURRENT_BASELINE.md](/mnt/c/Users/yuyix/Desktop/agent-swarm/agent-swarm-cognition/CURRENT_BASELINE.md)
- [docs/runtime/runtime_contract.md](/mnt/c/Users/yuyix/Desktop/agent-swarm/docs/runtime/runtime_contract.md)
- [docs/runtime/multi_worker_contract.md](/mnt/c/Users/yuyix/Desktop/agent-swarm/docs/runtime/multi_worker_contract.md)
- [docs/runtime/artifact_trust_contract.md](/mnt/c/Users/yuyix/Desktop/agent-swarm/docs/runtime/artifact_trust_contract.md)
- [docs/runtime/failure_recovery_contract.md](/mnt/c/Users/yuyix/Desktop/agent-swarm/docs/runtime/failure_recovery_contract.md)
- [docs/runtime/replay_state_contract.md](/mnt/c/Users/yuyix/Desktop/agent-swarm/docs/runtime/replay_state_contract.md)
- [docs/runtime/merge_gate_contract.md](/mnt/c/Users/yuyix/Desktop/agent-swarm/docs/runtime/merge_gate_contract.md)
- [agent-swarm-cognition/current-system-structure/05-change-impact/工作者校验到最终闸门失效链.md](/mnt/c/Users/yuyix/Desktop/agent-swarm/agent-swarm-cognition/current-system-structure/05-change-impact/工作者校验到最终闸门失效链.md)

## 检测总原则

- 检测必须是确定性的（deterministic）：同一组输入来源必须得到同一结论。
- 检测必须是人工维护的（manually curated）：由人工按固定步骤检查，不依赖自动联想。
- 检测只接受已发布或已冻结的规范来源，不接受聊天推断、总结性转述或收尾文档（closeout）复制。
- 当认知笔记与运行时仓库真相冲突时，以当前基线列出的规范来源为准。
- 检测只判断“是否失真”，不扩展本体（ontology），不创建新的本体顶层分类（top-level category），不改写现有运行时语义。

## 检测输入与输出

### 输入

- 当前基线指定的规范运行时来源
- 当前认知笔记中的 `canonical_sources`
- 导航层现有入口、链接目标、失效链顺序
- 现有不变量命名、状态分类、运行时流顺序

### 输出

- `未失真`
- `疑似失真，需手工复核`
- `确认失真，必须进入更新协议`

## 失真信号总表

```yaml
drift_signals:
  - deleted_runtime_contract_reference
  - invalid_navigation_target
  - nonexistent_invariant
  - stale_runtime_flow
  - broken_invalidation_chain
  - orphan_navigation_node
```

## 六类失真信号

### 运行时契约引用已删除

- 信号标识：`deleted_runtime_contract_reference`
- 定义：
  - 某篇认知笔记仍引用一个已删除、已移出当前基线，或已不再属于规范来源集合的运行时契约路径，导致认知无法回指当前真相。
- 触发条件：
  - `canonical_sources` 中的运行时契约文件不存在。
  - `CURRENT_BASELINE.md` 不再把该来源视为 `current`，但认知仍把它当成当前事实依据。
  - 原路径被替换为新规范契约，而认知没有同步调整。
- 检测方法：
  - 逐条核对认知笔记的 `canonical_sources` 是否存在于仓库。
  - 对照 `CURRENT_BASELINE.md` 与 `README.md`，确认该来源是否仍属于当前发布真相。
  - 若旧路径失效，再检查是否已有明确替代路径；没有明确替代路径时，不得自行猜测映射。
- 允许证据：
  - 仓库中真实存在或不存在的文件路径。
  - `CURRENT_BASELINE.md` 的当前来源分类。
  - `README.md`、`reports/runtime/runtime_release_index.yaml`、规范收尾文档的发布指针。
- 误报边界：
  - 文件仍存在但仅从 `current` 降为 `historical` 或 `foundation` 时，不自动判定为错误；只有当认知仍把它表述为当前发布真相时，才构成失真。
  - 仅因路径在收尾文档中再次出现，不足以证明它仍是当前规范来源。
- 处置动作：
  - 将对应认知条目标记为“确认失真”。
  - 进入更新协议，修正 `canonical_sources` 与状态分类。
  - 若当前基线尚未明确替代来源，先阻断认知更新，等待基线澄清，而不是重建真相。

### 导航目标无效

- 信号标识：`invalid_navigation_target`
- 定义：
  - 导航层中的某个入口、索引或链接目标不存在、重命名后未同步，或已不再对应当前主笔记，导致确定性导航失效。
- 触发条件：
  - 导航文档中的链接目标文件不存在。
  - 目标文件存在，但其主对象已经变更，不再匹配原导航入口。
  - 导航层把多个不同主对象错误收束到同一目标。
- 检测方法：
  - 从导航入口逐条打开目标路径，确认目标文件存在。
  - 读取目标文件的标题、`node_kind`、主对象描述，确认与导航入口声明一致。
  - 对失效链索引与信任地图，复核“入口名 -> 主笔记”是否仍是一对一关系。
- 允许证据：
  - 仓库内实际文件路径。
  - 目标笔记的标题、`node_kind`、主对象字段。
  - `失效链索引.md`、`运行时信任地图.md`、`当前系统结构.md` 的显式链接关系。
- 误报边界：
  - 仅因目标文件正文增加更多上下文，不构成导航目标无效。
  - 仅因一个入口同时列出多篇“辅助读取”文档，不构成失真；失真只在主目标不再可达或不再匹配时成立。
- 处置动作：
  - 修正导航链接或索引分组。
  - 若目标主对象已迁移，先更新主笔记，再更新导航入口。
  - 若导航层无法唯一指向主笔记，必须拆分入口，不得用模糊描述暂时替代。

### 不变量不存在

- 信号标识：`nonexistent_invariant`
- 定义：
  - 认知笔记声称存在某个治理不变量，但当前规范来源中没有该不变量、该不变量已被移除，或其约束边界已不存在。
- 触发条件：
  - 认知中引用的不变量名称无法在现有治理不变量笔记或运行时契约中定位。
  - 认知把历史阶段或 foundation 行为误写成当前不变量。
  - 不变量的强约束已经在运行时契约中取消，但认知仍把它作为当前闸门条件。
- 检测方法：
  - 从认知笔记中的 `invariants` 字段出发，逐项回查对应治理不变量笔记与运行时契约。
  - 核对不变量是否仍被 `CURRENT_BASELINE.md` 所指向的当前发布路径使用。
  - 对比不变量名称、适用阶段与约束语义，不允许只做近义匹配。
- 允许证据：
  - `03-governance-invariants/` 下的现有不变量笔记。
  - `docs/runtime/*.md` 中显式写出的 gate、state 或 failure rule。
  - 当前基线指定的发布收尾文档与发布索引。
- 误报边界：
  - 不变量名称保持不变但例子更新，不构成失真。
  - 不变量在 foundation source 仍存在，不代表它是当前发布不变量；只有被认知误表述为 current 时才算失真。
- 处置动作：
  - 删除不存在的不变量引用，或改回当前真实不变量。
  - 若不变量只是状态分类错误，修正 `current`、`historical`、`foundation`、`superseded` 标记。
  - 若运行时契约本身不清晰，先记录为待澄清，不允许凭经验续写。

### 运行时流已陈旧

- 信号标识：`stale_runtime_flow`
- 定义：
  - 认知层对执行顺序、信任传播顺序、闸门位置或状态转换的描述，已不再匹配当前运行时流。
- 触发条件：
  - 认知描述的步骤顺序与当前契约或实现顺序不一致。
  - 上游到下游的传播关系已改变，但认知仍使用旧顺序。
  - 当前流新增硬性闸门，认知完全未纳入。
- 检测方法：
  - 以当前基线的运行时契约为主，逐步核对认知里的 flow 顺序、输入输出与状态转移。
  - 对执行流笔记，检查 `reads`、`writes`、`depends_on` 是否仍能覆盖当前路径。
  - 对信任传播与最终闸门链路，复核是否仍满足“同一失败输入得到同一传播结论”。
- 允许证据：
  - `docs/runtime/runtime_contract.md`
  - `docs/runtime/multi_worker_contract.md`
  - `docs/runtime/artifact_trust_contract.md`
  - `docs/runtime/failure_recovery_contract.md`
  - `docs/runtime/replay_state_contract.md`
  - `docs/runtime/merge_gate_contract.md`
  - 与这些契约一致的当前 runtime 源码路径
- 误报边界：
  - 仅增加解释性语句、日志或注释，不构成运行时流已陈旧。
  - 若顺序未变，只是新增非规范实现细节，也不应强迫认知扩写。
- 处置动作：
  - 更新最小受影响笔记集合，优先修正 flow 顺序、读写边与闸门位置。
  - 若变化会连带影响信任地图或失效链索引，必须一并进入更新协议。
  - 禁止通过复制新的收尾长文来“刷新”认知。

### 失效链断裂

- 信号标识：`broken_invalidation_chain`
- 定义：
  - 认知中的失效传播链已经缺环、错序、跨层混写，或不能再解释当前运行时中的下游阻断结果。
- 触发条件：
  - 失效链中的某一环已被删除、改名或移位，但链条未同步。
  - 上游失败不再能推导到认知描述的下游结果。
  - 认知把 validation 失效、replay 失效、基线漂移失效混成同一主链。
- 检测方法：
  - 从 `05-change-impact/` 主笔记出发，逐环比对当前契约中的失败传播规则。
  - 核对链条中的每一环是否仍有对应实体、执行流、状态工件或闸门。
  - 用当前契约中的失败状态与阻断条件验证链条能否闭合到最终结论。
- 允许证据：
  - [agent-swarm-cognition/current-system-structure/05-change-impact/工作者校验到最终闸门失效链.md](/mnt/c/Users/yuyix/Desktop/agent-swarm/agent-swarm-cognition/current-system-structure/05-change-impact/工作者校验到最终闸门失效链.md)
  - [agent-swarm-cognition/current-system-structure/失效链索引.md](/mnt/c/Users/yuyix/Desktop/agent-swarm/agent-swarm-cognition/current-system-structure/失效链索引.md)
  - `docs/runtime/failure_recovery_contract.md`
  - `docs/runtime/artifact_trust_contract.md`
  - `docs/runtime/merge_gate_contract.md`
  - `docs/runtime/replay_state_contract.md`
- 误报边界：
  - 同一链条增加了更清晰的中文解释，不构成断裂。
  - 链条中的辅助读取文档变多，不等于主链变化；只有传播语义或主顺序变化才算失真。
- 处置动作：
  - 优先修复主链顺序与链条边界。
  - 若现有链条已经无法稳定表达当前失败传播，必须拆分为多个确定性入口，而不是堆叠解释。
  - 修复后同步复核信任地图与相关执行流笔记。

### 导航节点孤立

- 信号标识：`orphan_navigation_node`
- 定义：
  - 某个导航节点仍然存在，但已不被任何有效入口引用，或它引用的上游、下游关系都已消失，导致节点无法在确定性导航层中承担位置。
- 触发条件：
  - 某篇导航笔记不再被 `当前系统结构`、层级地图、信任地图或失效链索引引用。
  - 节点仍在，但其上游或下游唯一关系已删除，成为孤立说明页。
  - 节点内容重复现有入口，却没有独立导航职责。
- 检测方法：
  - 从主入口文档反查每个导航节点是否仍有至少一个确定性入口。
  - 检查该节点是否仍链接到有效主对象，而不是只剩重复摘要。
  - 核对其存在是否提高导航可达性；如果不提高，就视为孤立风险。
- 允许证据：
  - `当前系统结构.md`
  - `运行时层级地图.md`
  - `运行时信任地图.md`
  - `失效链索引.md`
  - 被检查节点本身的链接与职责描述
- 误报边界：
  - 某节点入口较少，不自动构成孤立；只要它仍承担唯一且有效的导航职责，就不算失真。
  - 单篇 note 暂时没有被二级索引引用，但仍被顶层入口直接引用时，不构成孤立。
- 处置动作：
  - 若节点仍有独立价值，补回唯一确定性入口。
  - 若节点只是重复摘要，移除或并回现有导航，不得形成功能目录化口吻（feature catalog）式堆叠。
  - 若孤立源于上游主对象迁移，先修主对象，再修导航层。

## 手工复核流程

1. 先确认基线：
   - 以 [agent-swarm-cognition/CURRENT_BASELINE.md](/mnt/c/Users/yuyix/Desktop/agent-swarm/agent-swarm-cognition/CURRENT_BASELINE.md) 指向的 `current` 来源作为唯一比对基线。
2. 再定位主对象：
   - 确认被检笔记的主对象是 `baseline`、`entity`、`flow`、`invariant`、`artifact` 或 `impact` 中哪一类，不得跨类补救。
3. 再收集证据：
   - 只收集仓库中的显式路径、契约文本、当前基线状态与认知 note 的显式字段。
4. 再做信号判定：
   - 逐条检查六类信号，记录“命中 / 未命中 / 证据不足”。
5. 最后归并结论：
   - 单一轻微信号且可直接修正：记为“确认失真，最小更新”。
   - 多个信号同时命中：记为“确认失真，需联动更新”。
   - 证据不足：记为“疑似失真，等待基线或契约澄清”。

## 与认知更新协议的衔接

认知失真检测不直接重写内容，只负责把失真证据压缩成更新输入。进入更新时，至少要回填以下字段：

- `changed_entity`
- `changed_flow`
- `changed_invariant`
- `changed_artifact_edges`

衔接规则如下：

- 命中“运行时契约引用已删除”时，优先回填 `changed_entity` 或 `changed_flow`，并补充失效来源路径。
- 命中“导航目标无效”或“导航节点孤立”时，优先回填受影响的导航入口与目标笔记，不得顺手扩写无关摘要。
- 命中“不变量不存在”时，必须回填 `changed_invariant`，并标记当前状态分类是否错误。
- 命中“运行时流已陈旧”时，至少回填 `changed_flow` 与 `changed_artifact_edges`。
- 命中“失效链断裂”时，必须同时列出受影响的 `impact` 笔记、关联 flow 与下游闸门。

上述衔接默认同时遵循 [认知更新协议](/mnt/c/Users/yuyix/Desktop/agent-swarm/agent-swarm-cognition/GOVERNANCE/cognition-update-protocol.md) 与 [agent-swarm-cognition/UPDATE_POLICY.md](/mnt/c/Users/yuyix/Desktop/agent-swarm/agent-swarm-cognition/UPDATE_POLICY.md) 的必答问题、最小更新原则与治理约束。

## 禁止事项

- 禁止把失真检测写成语义图（semantic graph）推断。
- 禁止自动联想（autonomous linking）新关系。
- 禁止生成 AI 关系补全（AI generated relationships）。
- 禁止根据历史收尾文档反推当前真相。
- 禁止把 foundation source 直接当成 `current` 发布真相。
- 禁止把一次失真检测扩写成功能目录化口吻、路线图或 planner 设想。
- 禁止在没有规范来源的情况下，用“看起来合理”的总结替代证据。
- 禁止为检测方便而新增本体顶层分类。

## 结论约束

- 认知层只能投影当前可追溯的 runtime truth。
- 一旦失真被确认，更新必须沿最小受影响集合展开。
- 若规范来源尚未稳定，允许暂缓更新，但不允许伪造稳定认知。
