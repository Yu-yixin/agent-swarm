---
tags:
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
