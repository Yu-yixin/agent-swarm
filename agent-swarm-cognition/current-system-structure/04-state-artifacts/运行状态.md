---
tags:
  - 状态工件
---
# 运行状态

主对象：当前已发布运行时（released runtime）中的运行状态（Run State）状态工件。

- `node_kind`: `artifact`
- `status`: `current`

## 规范来源（Canonical Sources）

- [src/swarm_orchestrator/runtime/state/recovery_state.py](/mnt/c/Users/yuyix/Desktop/agent-swarm/src/swarm_orchestrator/runtime/state/recovery_state.py)
- [docs/runtime/replay_state_contract.md](/mnt/c/Users/yuyix/Desktop/agent-swarm/docs/runtime/replay_state_contract.md)
- [docs/runtime/failure_recovery_contract.md](/mnt/c/Users/yuyix/Desktop/agent-swarm/docs/runtime/failure_recovery_contract.md)

## 运行角色（Runtime Role）

运行状态（Run State）是一次运行（run）的顶层持久化快照，用来记录基线、阶段、时间戳、工件根目录、重放来源和最终闸门路径，保证后续恢复、合并和审计都引用同一份运行级真相。

## 读取内容（Reads）

- 运行启动时的基线与参数
- 执行阶段中的工作者计数与层级信息
- 清理结果与最终闸门路径
- 重放来源运行标识（replay source run id）

## 写入内容（Writes）

- `run_state.yaml`
  - `run_id`
  - `status`
  - `base_branch`
  - `frozen_base_ref`
  - `artifact_root`
  - `output_root`
  - `worker_count`
  - `replay_source_run_id`
  - `execution_layers`
  - `cleanup`
  - `final_gate_path`

## 依赖项（Depends On）

- 多工作者监督器（Multi-Worker Supervisor）初始化与收尾流程
- 冻结基线引用不变量（Frozen Base Ref Invariant）
- 清理校验结果（cleanup verification result）
- 恢复状态存储（recovery state store）

## 不变量（Invariants）

- `run_state.yaml` 必须代表单一运行（single run）的顶层事实
- 运行状态中的冻结基线引用（frozen base ref）不得在同一运行中漂移
- 恢复与重放只能基于已持久化的运行状态，而不是临时输出
- 最终闸门路径（final gate path）必须指向本次运行生成的实际工件

## 变更影响（Impact If Changed）

- 会影响失败恢复（failure recovery）读取入口
- 会影响合并闸门（merge gate）与最终闸门（final gate）的上下文解释
- 会影响对一次运行是否已完成、可重放、可审计的判断

## 未知项（Unknowns）

- 未来是否会把更多监督器阶段结果纳入 `run_state.yaml`，还是继续把细节保留在专门的旁路状态文件中。
