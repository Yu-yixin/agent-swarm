---
tags:
  - 当前基线
---
# 当前基线

当前基线（Current Baseline）文件用于标识 `agent-swarm` 的派生系统地图（derived system map）当前应指向哪组运行时真相来源。运行时仓库（runtime repository）仍然是唯一事实来源（source of truth）。

## 当前发布真相

- 当前发布基线（released baseline）：`parallel-execution-v1`
- 规范发布来源（canonical release source）：[reports/runtime/parallel_execution_v1_release_closeout.md](/mnt/c/Users/yuyix/Desktop/agent-swarm/reports/runtime/parallel_execution_v1_release_closeout.md)
- 规范发布索引（canonical release index）：[reports/runtime/runtime_release_index.yaml](/mnt/c/Users/yuyix/Desktop/agent-swarm/reports/runtime/runtime_release_index.yaml)
- 规范对账来源（canonical reconciliation source）：[reports/runtime/parallel_execution_release_reconciliation.md](/mnt/c/Users/yuyix/Desktop/agent-swarm/reports/runtime/parallel_execution_release_reconciliation.md)
- 仓库级发布指针（repository-level release pointer）：[README.md](/mnt/c/Users/yuyix/Desktop/agent-swarm/README.md)

## 真相来源状态分类

本文件中的运行时真相来源（runtime truth sources）必须显式标注以下四种 `truth_status` 之一：

- `current`
- `historical`
- `superseded`
- `reconciliation`

- `current`
  - [README.md](/mnt/c/Users/yuyix/Desktop/agent-swarm/README.md)
  - [reports/runtime/parallel_execution_v1_release_closeout.md](/mnt/c/Users/yuyix/Desktop/agent-swarm/reports/runtime/parallel_execution_v1_release_closeout.md)
  - [reports/runtime/runtime_release_index.yaml](/mnt/c/Users/yuyix/Desktop/agent-swarm/reports/runtime/runtime_release_index.yaml)
- `historical`
  - [reports/runtime/parallel_execution_auto_merge_retry_closeout.md](/mnt/c/Users/yuyix/Desktop/agent-swarm/reports/runtime/parallel_execution_auto_merge_retry_closeout.md)
- `superseded`
  - [reports/runtime/parallel_execution_self_review_and_merge.md](/mnt/c/Users/yuyix/Desktop/agent-swarm/reports/runtime/parallel_execution_self_review_and_merge.md)
  - [reports/runtime/parallel_execution_merge_closeout.md](/mnt/c/Users/yuyix/Desktop/agent-swarm/reports/runtime/parallel_execution_merge_closeout.md)
  - [reports/runtime/parallel_execution_v1_main_branch_closeout.md](/mnt/c/Users/yuyix/Desktop/agent-swarm/reports/runtime/parallel_execution_v1_main_branch_closeout.md)
- `reconciliation`
  - [reports/runtime/parallel_execution_release_reconciliation.md](/mnt/c/Users/yuyix/Desktop/agent-swarm/reports/runtime/parallel_execution_release_reconciliation.md)

## 基础实现参照

- 以下来源可以作为基础实现参照（implementation references）存在，但它们不是 `truth_status`：
  - [src/swarm_orchestrator/orchestrator.py](/mnt/c/Users/yuyix/Desktop/agent-swarm/src/swarm_orchestrator/orchestrator.py)
  - [src/swarm_orchestrator/worktree.py](/mnt/c/Users/yuyix/Desktop/agent-swarm/src/swarm_orchestrator/worktree.py)
- 其他 note 中若出现 `status: foundation`，那是 note status，不是本文件中的 `truth_status`

## 规则

- 本文件只指向规范运行时来源（canonical runtime sources），不复制发布收尾文档（release closeout）内容
- 本文件中的运行时真相来源必须显式标注 `current`、`historical`、`superseded` 或 `reconciliation` 之一
- `reconciliation` 来源只用于裁定发布来源状态冲突，不得单独作为当前执行流、实体职责或治理不变量的事实依据
- 当历史 closeout 与规范发布文档（canonical release documents）冲突时，以 `reconciliation` 来源中的对账结论为准
- 未在本文件中获得显式状态分类的来源，禁止进入认知更新、事故映射或基线复核结论
- 基础实现参照可以仍然存在于代码中，但不代表当前已发布运行时路径（released runtime path），也不得被当作当前发布真相依据

## cognition baseline 固化点

- 当前 cognition baseline 收尾文件：
  - [PHASE_1_CLOSEOUT.md](/mnt/c/Users/yuyix/Desktop/agent-swarm/agent-swarm-cognition/PHASE_1_CLOSEOUT.md)
- 当前结构入口：
  - [当前系统结构](/mnt/c/Users/yuyix/Desktop/agent-swarm/agent-swarm-cognition/current-system-structure/当前系统结构.md)
