# 认知笔记模板

## 使用范围

本模板只用于新增真正应该存在于 cognition graph 中的认知笔记（cognition note）。

本模板不用于：

- runtime source 镜像
- contract source 镜像
- release artifact 镜像
- 占位 stub
- “以后再补”的空壳笔记

## 使用前检查

- 目标已经完成缺失节点分类
- 目标被判定为 `graph_eligible: true`
- 目标属于现有 ontology category
- 目标不是 `src/*`
- 目标不是 `docs/runtime/*`
- 目标不是 `reports/runtime/*`
- 目标不是 plain source reference
- graph-visible basename 不冲突

## Frontmatter

```yaml
---
tags:
  - <中文类别标签>
aliases:
  - <中文主别名，可与标题一致>
  - <英文术语，仅作 secondary mapping，可选>
---
```

## 正文模板

```md
# <中文标题>

## 目标

<说明这篇 note 为什么应该存在于 cognition graph 中。>

## 上下文

<说明该对象位于什么 runtime / governance / architecture 上下文中。>

## 核心定义

主对象：<单一主对象中文名>

- `node_kind`: `<baseline | entity | flow | invariant | artifact | impact>`
- `status`: `<current | historical | foundation | superseded>`

<说明该对象是什么、边界是什么、不是什么。>

## 与其他节点关系

### 上游关系

- <现有上游节点或普通文本名称>

### 下游关系

- <现有下游节点或普通文本名称>

### 同层关系

- <相关但不构成上下游的节点>

## Runtime Source References

- `src/...`
- `docs/runtime/...`
- `reports/runtime/...`

## Known Constraints

- <已确认的边界条件>
- <必须遵守的不变量或治理限制>

## Validation

- `primary_subject_clear`: YES / NO
- `canonical_sources_traceable`: YES / NO
- `plain_source_reference_only`: YES / NO
- `no_external_markdown_links`: YES / NO
- `no_bare_wikilinks`: YES / NO
- `no_empty_stub`: YES / NO
- `graph_eligible`: YES / NO
- `basename_unique`: YES / NO
- `language_policy_pass`: YES / NO

## Related Notes

- <只链接到已经存在的内部认知笔记；未创建目标只能写普通文本，不写 link>
```

## Authoring 规则

- source reference 只能作为 plain text 或代码样式路径
- 不允许外部 Markdown 链接
- 不允许 bare wikilink
- 不允许 placeholder note
- 不允许 empty stub
- 每篇 note 必须有 `Validation` section
