# 认知笔记写作契约

## 目的

本契约用于约束新增 cognition note 的写作方式，确保：

- 只补齐真正应该存在的认知节点
- 不把 runtime source 误写成 cognition node
- 不把 contract source 误写成 cognition node
- 不制造占位暗节点
- 不让 graph renderer 与 unresolved governance contract 脱节

本契约不授权：

- 修改 runtime repo
- 新增 ontology category
- 重构 navigation structure
- 自动生成低质量 note
- 用 live link 代替治理分类

## 规范来源

- `agent-swarm-cognition/NOTE_CONTRACTS.md`
- `agent-swarm-cognition/LANGUAGE_POLICY.md`
- `agent-swarm-cognition/GOVERNANCE/未解析节点治理协议.md`
- `agent-swarm-cognition/ONTOLOGY.md`

## 准入条件

只有同时满足以下条件，才允许创建新 note：

- 已完成缺失节点分类
- 目标被判定为 `graph_eligible: true`
- 目标属于现有 ontology category
- 目标具有单一 primary subject
- 目标可以给出 canonical sources
- 目标不是 plain source reference
- 目标不是占位暗节点
- graph-visible basename 不冲突

若任一条件不满足，不得创建 note。

## 核心规则

### 单一主对象

- 一篇 note 只能有一个 primary subject
- 不允许把多个实体、多个流、多个工件混写进一篇 note
- 若对象边界不清，先回到 inventory/classification，不直接起草

### 中文主表达

- 标题必须使用中文
- section heading 必须使用中文
- tags 必须使用中文
- aliases 如存在，中文必须 primary，英文只能作 secondary mapping
- 英文术语仅允许在首次出现时括号映射

### Plain Source Reference

- runtime source、contract source、release source 只能写成 plain source reference
- 推荐形式为代码样式路径，例如 `docs/runtime/merge_gate_contract.md`
- 不允许把外部 source 写成 Markdown 链接
- 不允许把 source path 写成 graph node

### 内部链接

- 只有目标 note 已存在时，才允许使用内部 Markdown 链接
- 未创建的 note 不得先写成 live link
- 不允许 bare wikilink
- 不允许用未解析 link 占位等待未来补文

### 无空 Stub

- 不允许创建只有标题和占位语的空 note
- 不允许出现“待补充”“TBD”“以后再写”“内容暂缺”作为主要正文
- 若尚无足够事实支撑完整结构，应暂缓创建，而不是创建 stub

### Validation 必填

每一篇新 note 都必须包含 `Validation` section，至少覆盖：

- `canonical_sources_traceable`
- `plain_source_reference_only`
- `no_external_markdown_links`
- `no_bare_wikilinks`
- `no_empty_stub`
- `graph_eligible`
- `basename_unique`
- `language_policy_pass`

## 标准结构

新增 note 应默认包含以下结构：

- `目标`
- `上下文`
- `核心定义`
- `与其他节点关系`
- `Runtime Source References`
- `Known Constraints`
- `Validation`
- `Related Notes`

允许按 note 类型增补 `运行角色（Runtime Role）`、`读取内容（Reads）`、`写入内容（Writes）`、`变更影响（Impact If Changed）`、`未知项（Unknowns）`，但不得删除：

- `核心定义`
- `Runtime Source References`
- `Validation`

## 禁止模式

- external markdown link
- bare wikilink
- unresolved live link
- runtime source graphification
- contract source graphification
- placeholder note
- empty stub
- ontology reclassification
- navigation-driven overlinking
- 为了点亮图谱而补文

## 校验要求

新增或重写 note 后，至少应复查：

- `agent-swarm-cognition/scripts/validate_unresolved_node_governance.sh`
- 无 external Markdown links
- 无 bare wikilinks
- 无缺失内部 Markdown 目标
- 无 duplicate basename
- 无 runtime source graph pollution
- 无 contract source graph pollution

## 失败处理

若出现以下任一情况，应回退到 inventory/classification，而不是继续写作：

- 无法确认 graph eligibility
- 无法给出 canonical sources
- 发现目标只是 source reference
- 发现目标只是占位暗节点
- 发现对象边界不清
- 发现会引起 basename collision
- 发现只能写出空 stub

## 完成定义

一篇新增 cognition note 只有在以下条件全部满足时，才算完成：

- 标题、tags、主表达为中文
- primary subject 明确
- canonical sources 可追溯
- source references 全为 plain text 或代码样式路径
- 无外部 Markdown 链接
- 无 bare wikilink
- 无空 stub
- `Validation` section 完整
- 只链接到已存在的内部 note
- 不引入新的 unresolved governance 问题
