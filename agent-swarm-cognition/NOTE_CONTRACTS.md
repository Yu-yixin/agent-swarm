---
tags:
  - 笔记契约
aliases:
  - 笔记契约
---
# 笔记契约

## 必填字段

- `node_kind`
- `status`
- `canonical_sources`
- `runtime_role`
- `reads`
- `writes`
- `depends_on`
- `invariants`
- `impact_if_changed`
- `unknowns`

## 状态值

- `current`
  - 当前发布真相（release truth）
- `historical`
  - 仍可参考，但不是当前 truth
- `foundation`
  - 仍存在于代码中，但不是当前发布路径（released path）
- `superseded`
  - 已被 reconciliation 明确降级

## 规则

- 一篇笔记（note）只能有一个 primary subject
- 每条事实都必须指向 canonical runtime repo source
- `unknowns` 只记录未验证问题
- `unknowns` 不得演化成 brainstorming
- note 必须保持 concise、structural、traceable

## 语言规则

- 标题默认使用中文标题
- section headings 默认使用中文
- explanations 默认使用中文
- 英文术语应在正文首次出现时以括号映射保留
- 英文术语只作为 secondary mapping，不得成为主体表达

## 显示契约

- graph-visible title、label 与 wikilink display 必须默认使用中文
- 如需保留英文术语，只能作为括号映射、secondary alias 或精确字段说明
- 不允许 `\[\[中文对象|english-display\]\]`
- 不允许 `\[\[english-object\]\]` 作为当前认知层的主显示入口
- 如存在 `aliases`，必须满足“中文 primary、英文 secondary”
- 如未来引入 `display_label`、`graph_label` 或同类 display-facing metadata，其值必须默认使用中文

## 链接契约

- 指向现有 cognition note 的内部引用，才允许使用 Markdown 链接
- vault 外部 runtime source、contract source、release source 只能写成 plain source reference，例如 `docs/runtime/merge_gate_contract.md`
- 未创建的 note 名称不得先写成 live link
- 示例中的 wikilink 必须转义，避免文档示例自身生成暗节点
- graph-visible 范围内的 basename 必须保持唯一

## 标签规则

- tags 如存在，必须全部使用中文
- tags 只用于确定性导航，不用于语义推断
- 建议优先使用类别标签，例如：`运行时实体`、`执行流`、`治理不变量`、`状态工件`、`失效链`
- 状态或层级标签必须使用中文，例如：`当前基线`、`基础层`

## 禁止模式

- long log copy
- benchmark dump
- duplicated release summary
- semantic memory language
- AI philosophy
- unsupported claims
- english-first display metadata
