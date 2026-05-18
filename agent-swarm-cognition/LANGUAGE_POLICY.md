---
tags:
  - 中文策略
aliases:
  - 中文输出策略
---
# 中文输出策略

## 核心规则

所有 Obsidian 输出默认使用中文。

## 语言策略

- 中文负责理解
- 英文负责精确映射

## 命名规则

- 标题格式必须采用：`中文标题`
- 不允许纯英文标题
- 不允许把英文术语堆叠成主表达
- 英文术语必须在正文首次出现时括号映射

## 章节规则

- section headings 使用中文
- explanations 使用中文
- canonical 英文术语允许保留
- 英文术语必须作为 secondary mapping，而不是 primary wording

## 显示层规则

- graph-visible label 必须采用中文主显示
- wikilink 如使用显示别名，显示面必须是中文，不得把英文放在 `|` 后侧作为主显示
- aliases 如存在，中文 alias 必须排在 primary 位置，英文 alias 只能作为 secondary mapping
- display-facing metadata 如存在，必须优先输出中文值
- 不得为了“兼容旧称呼”把英文短语提升为图谱主标签

## 标题示例

- `# 工作树隔离`
- `# 工件血缘`
- `# 合并闸门`

正文首次出现示例：

- `工作树隔离（Worktree Isolation）用于...`
- `工件血缘（Artifact Lineage）记录...`

## 语言校验（Language Lint）

### 违规类型

- `pure_english_title`
- `english_only_section_headers`
- `untranslated_template_sections`
- `english_primary_subject`
- `english_tag`
- `english_wikilink_display`
- `english_primary_alias`
- `english_graph_label`

### 校验目标

- sample notes 使用中文标题
- ontology docs 使用中文 heading
- templates 默认生成中文结构
- 英文术语保持 secondary position
- tags 使用中文
- graph-visible label 使用中文
- 英文 alias 只作为 secondary mapping

## 适用范围

- `current-system-structure/`
- 后续 cognition 层新增的 Obsidian 笔记
- 模板驱动的新 notes

## 禁止项

- pure english notes
- terminology dumping
- english-first display surface

## 标签规则

- 允许的中文标签示例：
  - `运行时实体`
  - `执行流`
  - `治理不变量`
  - `状态工件`
  - `失效链`
  - `当前基线`
  - `基础层`
  - `导航`
- 禁止英文标签，例如：
  - `runtime-entity`
  - `execution-flow`
  - `artifact-lineage`
  - `replay-flow`
