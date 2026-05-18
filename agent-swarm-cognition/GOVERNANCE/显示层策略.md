---
tags:
  - 治理
  - 显示层
aliases:
  - 显示层策略
---
# 显示层策略

## 目的

本文件定义认知层显示面（display layer）的中文优先规则，目标是消除 graph、导图与 UI 展示中的英文泄漏。

本策略只约束显示层，不改变本体结构、导航结构、语义边界或运行时仓库事实。

## 规范来源

- [中文输出策略](/mnt/c/Users/yuyix/Desktop/agent-swarm/agent-swarm-cognition/LANGUAGE_POLICY.md)
- [笔记契约](/mnt/c/Users/yuyix/Desktop/agent-swarm/agent-swarm-cognition/NOTE_CONTRACTS.md)
- [本体结构](/mnt/c/Users/yuyix/Desktop/agent-swarm/agent-swarm-cognition/ONTOLOGY.md)
- [当前系统结构](/mnt/c/Users/yuyix/Desktop/agent-swarm/agent-swarm-cognition/current-system-structure/当前系统结构.md)

## 适用范围

- `current-system-structure/` 下所有当前认知笔记
- `GOVERNANCE/` 下所有治理文档
- `REVIEWS/` 下所有审查文档
- 后续新增的 graph-visible metadata、wikilink、aliases 与 inline display labels

## 核心原则

- 中文优先显示（chinese first display）
- 英文只作精确映射（english as precision mapping）
- 显示层必须确定性（deterministic display surface）
- 不允许显示层英文泄漏
- 不借显示层修订改变语义层

## 显示源分类

```yaml
display_sources:
  - wikilink_labels
  - aliases
  - display_properties
  - graph_visible_metadata
  - inline_display_labels
```

## 链接显示规则（Wikilink）

### 允许

```markdown
[[多工作者监督器]]
[[工件血缘]]
[[运行时信任地图]]
[[多工作者监督器|多工作者监督器]]
```

### 禁止

```markdown
[[多工作者监督器|multi-worker-supervisor]]
[[artifact-lineage]]
[[运行时信任地图|runtime-trust-map]]
```

### 约束

- graph-visible wikilink 必须以中文显示
- 如文件名已经中文，本地链接应直接使用中文文件名
- 不得用英文 display alias 覆盖中文主显示
- 不得为了兼容旧入口保留英文 wikilink 作为图谱主入口

## 别名规则（Alias）

### 允许

```yaml
aliases:
  - 多工作者监督器
  - multi-worker-supervisor
```

### 禁止

```yaml
aliases:
  - multi-worker-supervisor
```

### 约束

- 如存在 `aliases`，第一个 alias 必须是中文主显示
- 英文 alias 只能作为 secondary mapping，不得单独充当唯一 alias
- 不得同时放入多个互相竞争的英文 primary alias
- 若没有明确别名需求，允许完全不设置 `aliases`

## 显示元数据规则（Display Metadata）

适用于未来如有引入的 `display_label`、`graph_label`、`title`、`label` 或同类 graph-visible metadata。

```yaml
display_surface_rules:
  - chinese_display_labels
  - chinese_graph_labels
  - chinese_primary_properties
```

- display-facing metadata 的主值必须使用中文
- 英文值只能作为 secondary mapping、括号映射或补充说明
- 不得把英文 metadata 用作 graph 主标签

## 行内显示规则（Inline Display）

- 行内链接、目录入口与引用标签如面向阅读或导图显示，主文字必须使用中文
- Markdown 链接如需显示文本，`[]` 内的可见标签必须优先使用中文
- 英文文件路径或仓库路径可以保留在链接目标中，但不可替代中文显示标签

## 迁移纪律

- 先检查 graph-visible surface，再决定是否修改正文
- 优先修复英文显示标签，不得借机重写语义段落
- 不得通过自动翻译批量生成 aliases
- 不得因为显示层对齐新增 ontology category 或 navigation path

## 校验清单

```yaml
display_validation:
  - no_english_graph_labels
  - no_english_wikilink_display
  - no_english_primary_aliases
  - graph_display_is_chinese
  - english_secondary_mapping_only
```

## 治理约束

- 本策略不授权新增语义层、记忆层或自动翻译层
- 本策略不改变 deterministic navigation 的人工维护边界
- 本策略只约束显示面，不改变 runtime truth、canonical source 或 update protocol
