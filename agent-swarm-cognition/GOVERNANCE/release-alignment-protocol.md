---
tags:
  - 治理
  - 发布对齐
  - 基线一致性
aliases:
  - 发布对齐协议
---
# 发布对齐协议

## 目标与边界

本文件定义 release/reconciliation 到 cognition baseline alignment 的协议，用于保证发布来源、truth classification 与 cognition baseline 保持一致。

本文件只负责：

- 对齐 canonical release 与 reconciliation documents
- 校正 truth status 边界
- 把 release change 正确导入既有治理闭环

本文件不负责：

- 改写 runtime truth 本身
- 从 historical closeout 重建当前真相
- 复制 closeout 内容到治理文档

## 规范来源

- [当前基线](/mnt/c/Users/yuyix/Desktop/agent-swarm/agent-swarm-cognition/CURRENT_BASELINE.md)
- [当前运行时基线](/mnt/c/Users/yuyix/Desktop/agent-swarm/agent-swarm-cognition/current-system-structure/00-baseline/当前运行时基线.md)
- [认知更新协议](/mnt/c/Users/yuyix/Desktop/agent-swarm/agent-swarm-cognition/GOVERNANCE/cognition-update-protocol.md)
- [治理评审产物](/mnt/c/Users/yuyix/Desktop/agent-swarm/agent-swarm-cognition/GOVERNANCE/governance-review-artifacts.md)
- [认知评审闸门](/mnt/c/Users/yuyix/Desktop/agent-swarm/agent-swarm-cognition/GOVERNANCE/cognition-review-gate.md)
- [认知失真检测](/mnt/c/Users/yuyix/Desktop/agent-swarm/agent-swarm-cognition/GOVERNANCE/cognition-drift-detection.md)
- [运行时事故映射](/mnt/c/Users/yuyix/Desktop/agent-swarm/agent-swarm-cognition/GOVERNANCE/runtime-incident-mapping.md)
- [规范运行时入口](/mnt/c/Users/yuyix/Desktop/agent-swarm/agent-swarm-cognition/GOVERNANCE/canonical-runtime-ingress.md)
- [闸门验证的真相分类](/mnt/c/Users/yuyix/Desktop/agent-swarm/agent-swarm-cognition/GOVERNANCE/gate-verified-truth-classification.md)
- [仓库说明（README.md）](/mnt/c/Users/yuyix/Desktop/agent-swarm/README.md)
- [并行执行 V1 发布收尾（parallel_execution_v1_release_closeout.md）](/mnt/c/Users/yuyix/Desktop/agent-swarm/reports/runtime/parallel_execution_v1_release_closeout.md)
- [运行时发布索引（runtime_release_index.yaml）](/mnt/c/Users/yuyix/Desktop/agent-swarm/reports/runtime/runtime_release_index.yaml)
- [并行执行发布对账（parallel_execution_release_reconciliation.md）](/mnt/c/Users/yuyix/Desktop/agent-swarm/reports/runtime/parallel_execution_release_reconciliation.md)

## 协议在治理生命周期中的位置

`release_change` 是 `reconciliation_update` 场景下的 derived release view，不是独立 ingress。该视图必须先折返到 canonical `runtime_change`，再固定流转为：

```text
reconciliation_update
-> runtime_change
-> governance_review
-> cognition_review_gate
-> cognition_update
-> drift_review
```

## 标准输入结构

以下结构只用于 release/reconciliation 场景下的局部视图，不替代 canonical `runtime_change`：

```yaml
release_change:
  canonical_release:
  reconciliation_documents:
  changed_truth_status:
  affected_navigation_maps:
  affected_notes:
```

## 真相来源分类对齐规则

- truth status 只能使用 [当前基线](/mnt/c/Users/yuyix/Desktop/agent-swarm/agent-swarm-cognition/CURRENT_BASELINE.md) 中已定义的四类：
  - `current`
  - `historical`
  - `superseded`
  - `reconciliation`
- `reconciliation` 只用于裁定来源状态冲突，不得单独建立当前执行流、实体职责或不变量语义。
- 未在 `CURRENT_BASELINE.md` 中显式分类的来源，不得进入 `release_change` 结论。
- 这里必须显式保持：
  - `no_unclassified_truth_sources`
  - `no_reconstructed_truth`
  - `no_closeout_duplication`

## 发布对齐确定性步骤

1. 先定位 `canonical_release`。
   只允许使用当前发布 closeout、release index 与 repository-level release pointer。

2. 再定位 `reconciliation_documents`。
   只允许使用已在 [当前基线](/mnt/c/Users/yuyix/Desktop/agent-swarm/agent-swarm-cognition/CURRENT_BASELINE.md) 中显式标为 `reconciliation` 的来源。

3. 再填写 `changed_truth_status`。
   只记录本次变化涉及哪些来源从一种 truth status 变到另一种 truth status。

4. 再填写 `affected_navigation_maps` 与 `affected_notes`。
   只列因 release/reconciliation 变化而必须更新的基线入口、导航入口与直接依赖当前真相的 notes。

5. 再完成 `CURRENT_BASELINE` 与 truth classification 更新，并写入 `governance_review_verification`。

6. 再进入 `governance_review -> cognition_review_gate -> drift_review`。
   不得直接进入 note 修改阶段。

## 与既有治理闭环的衔接

- `release_reconciliation` 必须同步更新 [当前基线](/mnt/c/Users/yuyix/Desktop/agent-swarm/agent-swarm-cognition/CURRENT_BASELINE.md) 与 truth classification，不允许只改导航 note 不改来源状态。
- `release_change` 可以由 [运行时事故映射](/mnt/c/Users/yuyix/Desktop/agent-swarm/agent-swarm-cognition/GOVERNANCE/runtime-incident-mapping.md) 中的“发布对账事故”触发，但本文件不重复定义 incident 分类体系。
- `affected_navigation_maps`、`affected_notes` 是 release 场景下对 `required_cognition_updates` 的聚焦表达，不另起平行协议。
- 本文件不得绕过 canonical `runtime_change`、`governance_review` 与 `cognition_review_gate`

## 触发基线复核的条件

- `current` 指针变化
- 发布指针冲突
- release index 与 reconciliation 结论冲突
- 需要依赖未分类来源才能建立当前真相
- `changed_truth_status` 涉及 `current`、`historical`、`superseded`、`reconciliation` 之间的边界重判

## 禁止事项与验收规则

### 禁止事项

- 禁止从历史 closeout、零散日志或收尾段落反推当前真相
- 禁止复制 release closeout 内容进治理文档
- 禁止把 note `status: foundation` 写成第五种 truth status
- 禁止绕过 governance review、review gate 与 drift review

### 验收规则

- `release_change` 结构必须完整
- release/reconciliation 必须同步更新 `CURRENT_BASELINE` 与 truth classification
- 不得出现未分类 truth source
- 不得出现 reconstructed truth
- 不得出现 closeout duplication
