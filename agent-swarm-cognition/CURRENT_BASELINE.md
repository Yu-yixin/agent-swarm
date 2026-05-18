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
- 仓库级发布指针（repository-level release pointer）：[README.md](/mnt/c/Users/yuyix/Desktop/agent-swarm/README.md)

## 来源分类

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
- `foundation`
  - [src/swarm_orchestrator/orchestrator.py](/mnt/c/Users/yuyix/Desktop/agent-swarm/src/swarm_orchestrator/orchestrator.py)
  - [src/swarm_orchestrator/worktree.py](/mnt/c/Users/yuyix/Desktop/agent-swarm/src/swarm_orchestrator/worktree.py)

## 规则

- 本文件只指向规范运行时来源（canonical runtime sources），不复制发布收尾文档（release closeout）内容
- 当历史 closeout 与规范发布文档（canonical release documents）冲突时，以 reconciliation state 为准
- foundation source 可以仍然存在于代码中，但不代表当前已发布运行时路径（released runtime path）

## cognition baseline 固化点

- 当前 cognition baseline 收尾文件：
  - [PHASE_1_CLOSEOUT.md](/mnt/c/Users/yuyix/Desktop/agent-swarm/agent-swarm-cognition/PHASE_1_CLOSEOUT.md)
- 当前结构入口：
  - [当前系统结构](/mnt/c/Users/yuyix/Desktop/agent-swarm/agent-swarm-cognition/current-system-structure/当前系统结构.md)
