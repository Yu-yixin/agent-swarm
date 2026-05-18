---
tags:
  - 状态工件
---
# 工件血缘

主对象：当前已发布运行时（released runtime）中的工件血缘（Artifact Lineage）状态工件。

- `node_kind`: `artifact`
- `status`: `current`

## 规范来源（Canonical Sources）

- [src/swarm_orchestrator/runtime/state/recovery_state.py](/mnt/c/Users/yuyix/Desktop/agent-swarm/src/swarm_orchestrator/runtime/state/recovery_state.py)
- [docs/runtime/failure_recovery_contract.md](/mnt/c/Users/yuyix/Desktop/agent-swarm/docs/runtime/failure_recovery_contract.md)
- [docs/runtime/replay_state_contract.md](/mnt/c/Users/yuyix/Desktop/agent-swarm/docs/runtime/replay_state_contract.md)

## 运行角色（Runtime Role）

工件血缘（Artifact Lineage）是运行时的信任运输记录（trust transport record），用来说明某个工件由谁产生、依赖了哪些上游、是否仍受信任，以及它能否在后续重放（replay）中被安全复用。

## 读取内容（Reads）

- 工作者产物声明（artifact declarations）
- 工作者状态中的提交与校验信息
- 上游依赖关系（upstream dependencies）
- 来源运行标识（source run id）

## 写入内容（Writes）

- `artifact_lineage.yaml`
  - `artifact_id`
  - `producer_worker`
  - `producer_commit`
  - `upstream_dependencies`
  - `trust_state`
  - `creation_timestamp`
  - `replay_compatible`
  - `path`
  - `source_run_id`

## 依赖项（Depends On）

- 恢复状态存储（recovery state store）
- 工作者校验结果（worker validation outcome）
- 依赖 DAG 的上游关系
- 冻结基线引用不变量（Frozen Base Ref Invariant）

## 不变量（Invariants）

- 工件血缘必须可追溯到单一生产者（single producer）
- 上游依赖变化会改变工件的受信任状态（trust state）
- 标记为不可重放兼容（not replay-compatible）的工件不得进入重放复用
- 工件血缘（Artifact Lineage）是运行时状态，不是知识图谱（knowledge graph）

## 变更影响（Impact If Changed）

- 会影响重放恢复流（Replay Recovery Flow）对可复用工件的判断
- 会影响下游工作者接收依赖输入时的可信边界
- 会影响最终对“哪个工件代表当前运行时真相”的解释

## 未知项（Unknowns）

- 未来是否会把目录级或文件级更细粒度的血缘字段纳入 `artifact_lineage.yaml`，还是继续保持当前以产物标识为中心的模型。
