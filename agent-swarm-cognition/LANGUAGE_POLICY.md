# 中文输出策略（Language Policy）

## 核心规则

所有 Obsidian 输出默认使用中文。

## 语言策略

- 中文负责理解
- 英文负责精确映射

## 命名规则

- 标题格式必须优先采用：`中文概念（English Term）`
- 不允许纯英文标题
- 不允许把英文术语堆叠成主表达

## 章节规则

- section headings 使用中文
- explanations 使用中文
- canonical 英文术语允许保留
- 英文术语必须作为 secondary mapping，而不是 primary wording

## 示例

- 工作树隔离（Worktree Isolation）
- 工件血缘（Artifact Lineage）
- 合并闸门（Merge Gate）

## 语言校验（Language Lint）

### 违规类型

- `pure_english_title`
- `english_only_section_headers`
- `untranslated_template_sections`
- `english_primary_subject`

### 校验目标

- sample notes 使用中文标题
- ontology docs 使用中文 heading
- templates 默认生成中文结构
- 英文术语保持 secondary position

## 适用范围

- `current-system-structure/`
- 后续 cognition 层新增的 Obsidian 笔记
- 模板驱动的新 notes

## 禁止项

- pure english notes
- terminology dumping
