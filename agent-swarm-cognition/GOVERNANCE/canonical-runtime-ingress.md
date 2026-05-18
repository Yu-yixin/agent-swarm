---
tags:
  - 治理
  - 规范入口
  - 运行时闭环
aliases:
  - 规范运行时入口
---
# 规范运行时入口

## 目的与边界

本文件定义 runtime-driven cognition governance 的唯一规范入口（canonical ingress），用于消除 release、incident、merge failure、enforcement hook 并行开启治理流的情况。

本文件只定义：

- 哪个结构是唯一治理入口
- 其他治理路径如何降级为派生视图（derived path）
- 哪些 direct path 必须被禁止

本文件不做：

- 新增 ontology category
- 新增 semantic layer
- 自动生成关系
- planner-driven path expansion

## 规范来源

- [认知更新协议](/mnt/c/Users/yuyix/Desktop/agent-swarm/agent-swarm-cognition/GOVERNANCE/cognition-update-protocol.md)
- [运行时事件集成](/mnt/c/Users/yuyix/Desktop/agent-swarm/agent-swarm-cognition/GOVERNANCE/runtime-event-integration.md)
- [运行时事故映射](/mnt/c/Users/yuyix/Desktop/agent-swarm/agent-swarm-cognition/GOVERNANCE/runtime-incident-mapping.md)
- [合并失败映射](/mnt/c/Users/yuyix/Desktop/agent-swarm/agent-swarm-cognition/GOVERNANCE/merge-failure-mapping.md)
- [发布对齐协议](/mnt/c/Users/yuyix/Desktop/agent-swarm/agent-swarm-cognition/GOVERNANCE/release-alignment-protocol.md)
- [认知强制钩子](/mnt/c/Users/yuyix/Desktop/agent-swarm/agent-swarm-cognition/GOVERNANCE/cognition-enforcement-hooks.md)
- [运行时闭环完整性审查](/mnt/c/Users/yuyix/Desktop/agent-swarm/agent-swarm-cognition/REVIEWS/runtime-closure-integrity-review.md)
- [治理路径唯一性审查](/mnt/c/Users/yuyix/Desktop/agent-swarm/agent-swarm-cognition/REVIEWS/governance-path-uniqueness-review.md)

## 规范生命周期

所有 runtime-driven cognition updates 必须统一折叠为：

```text
runtime_event
-> runtime_change
-> governance_review_artifact
-> cognition_review_gate
-> cognition_update
-> drift_review
```

## 规范入口规则

```yaml
canonical_ingress_rules:
  all_runtime_events:
    must_enter:
      - runtime_change

  forbidden:
    - direct_release_alignment_path
    - direct_incident_path
    - direct_merge_failure_path
    - direct_enforcement_hook_path
```

## 派生路径规则

- `runtime_change` 是唯一 canonical governance ingress。
- `runtime_event` 只负责说明变化来自哪一类 runtime event，不得直接替代 `runtime_change`。
- `incident` 只是事故视角映射，不是 ingress。
- `merge_failure` 只是 failure-specific 视图，不是 ingress。
- `release_change` 只是 reconciliation/update 场景下的局部视图，不是 ingress。
- `enforcement_hook` 只负责阻断 close，不负责开启独立治理路径。

## 直接路径禁止规则

- 不得从 `incident` 直接进入 note 修改。
- 不得从 `release_change` 直接进入 gate 或 note 修改。
- 不得从 `merge_failure` 直接给出最终 update 结论。
- 不得从 `enforcement_hook` 派生出平行 update protocol。

## 与现有文档的衔接

- [运行时事件集成](/mnt/c/Users/yuyix/Desktop/agent-swarm/agent-swarm-cognition/GOVERNANCE/runtime-event-integration.md) 负责定义 `runtime_event.type`。
- [认知更新协议](/mnt/c/Users/yuyix/Desktop/agent-swarm/agent-swarm-cognition/GOVERNANCE/cognition-update-protocol.md) 负责定义 `runtime_change` 与 `required_cognition_updates`。
- [治理评审产物](/mnt/c/Users/yuyix/Desktop/agent-swarm/agent-swarm-cognition/GOVERNANCE/governance-review-artifacts.md) 负责承接统一入口。
- [认知评审闸门](/mnt/c/Users/yuyix/Desktop/agent-swarm/agent-swarm-cognition/GOVERNANCE/cognition-review-gate.md) 负责验证 ingress 是否完整。

## 验收规则

- `runtime_change` 是唯一 ingress
- 不存在 direct release / incident / merge failure / hook path
- 不存在 parallel governance path
- 不新增 ontology top-level category
- navigation 仍保持 deterministic、manually curated
