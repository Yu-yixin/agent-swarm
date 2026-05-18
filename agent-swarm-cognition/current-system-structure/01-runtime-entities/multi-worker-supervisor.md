# 多工作者监督器（Multi-Worker Supervisor）

主对象：当前已发布运行时（released runtime）中的多工作者监督器（Multi-Worker Supervisor）。

- `node_kind`: `entity`
- `status`: `current`

## 规范来源（Canonical Sources）

- [src/swarm_orchestrator/runtime/multi_worker.py](/mnt/c/Users/yuyix/Desktop/agent-swarm/src/swarm_orchestrator/runtime/multi_worker.py)
- [docs/runtime/multi_worker_contract.md](/mnt/c/Users/yuyix/Desktop/agent-swarm/docs/runtime/multi_worker_contract.md)
- [docs/runtime/dependency_dag_contract.md](/mnt/c/Users/yuyix/Desktop/agent-swarm/docs/runtime/dependency_dag_contract.md)
- [docs/runtime/failure_recovery_contract.md](/mnt/c/Users/yuyix/Desktop/agent-swarm/docs/runtime/failure_recovery_contract.md)
- [docs/runtime/supervisor_digest_contract.md](/mnt/c/Users/yuyix/Desktop/agent-swarm/docs/runtime/supervisor_digest_contract.md)
- [docs/runtime/merge_gate_contract.md](/mnt/c/Users/yuyix/Desktop/agent-swarm/docs/runtime/merge_gate_contract.md)

## 运行角色（Runtime Role）

多工作者监督器（Multi-Worker Supervisor）是当前已发布编排权威（released orchestration authority），负责 DAG 顺序执行、重放决策（replay decision）持久化、反应器交接（reactor handoff）、合并闸门（merge gate）生成以及最终闸门（final gate）生成。

## 读取内容（Reads）

- 工作者规范（worker specs）与依赖声明（dependency declarations）
- git 中的冻结基线引用（frozen base ref）
- 请求重放时的来源状态（source state）
- 工作者校验报告（worker validation reports）与已收集的工作者工件（collected worker artifacts）
- final gate 生成阶段使用的反应器摘要（reactor digest）

## 写入内容（Writes）

- `dag_execution_trace.yaml`
- `run_state.yaml`
- `worker_state.yaml`
- `artifact_lineage.yaml`
- `recovery_decision.yaml`
- `replay_execution_trace.yaml`
- `merge_gate.yaml`
- `auto_merge_result.yaml`
- `final_gate.yaml`
- `supervisor-result.json`

## 依赖项（Depends On）

- 依赖 DAG 校验（dependency DAG validation）
- 工件总线布局（artifact bus layout）与所有权规则（ownership rules）
- 工作者校验契约（worker validation contract）
- 恢复规划器（recovery planner）
- 反应器摘要生成（reactor digest generation）
- 清理校验（cleanup verification）

## 不变量（Invariants）

- 上游依赖失败（failed upstream dependency）之后不得继续运行下游工作者（downstream workers）
- 受信任的重放复用（trusted replay reuse）只能来自已持久化的受信任状态（persisted trusted state）
- 最终闸门（final gate）必须由反应器摘要（reactor digest）与清理检查（cleanup checks）共同生成
- 即使工作者成功（worker success），清理失败（cleanup failure）仍可让整个运行（run）失败

## 变更影响（Impact If Changed）

- 这里的变化会影响工作者调度（worker scheduling）、重放复用（replay reuse）、合并就绪性（merge readiness）与最终闸门语义（final gate semantics）
- 工作者摘要字段（worker summary fields）的变化会传播到恢复状态（recovery state）、合并闸门（merge gate）与监督器结果结构（supervisor result structure）
- 清理校验（cleanup verification）的变化会直接传播到整个运行（run）的通过/失败结果（pass/fail outcome）

## 未知项（Unknowns）

- 较早的 [src/swarm_orchestrator/orchestrator.py](/mnt/c/Users/yuyix/Desktop/agent-swarm/src/swarm_orchestrator/orchestrator.py) foundation path 是否会长期与当前已发布运行时监督器路径（released runtime supervisor path）并存。
