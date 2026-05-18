# 工作者校验到最终闸门失效链（Worker Validation To Final Gate Invalidation Chain）

主对象：从工作者校验（worker validation）到最终闸门（final gate）的失效传播链（invalidation chain）。

- `node_kind`: `impact`
- `status`: `current`

## 规范来源（Canonical Sources）

- [src/swarm_orchestrator/runtime/result_validation.py](/mnt/c/Users/yuyix/Desktop/agent-swarm/src/swarm_orchestrator/runtime/result_validation.py)
- [src/swarm_orchestrator/runtime/multi_worker.py](/mnt/c/Users/yuyix/Desktop/agent-swarm/src/swarm_orchestrator/runtime/multi_worker.py)
- [src/swarm_orchestrator/runtime/merge_gate.py](/mnt/c/Users/yuyix/Desktop/agent-swarm/src/swarm_orchestrator/runtime/merge_gate.py)
- [src/swarm_orchestrator/runtime/supervisor_digest_gate.py](/mnt/c/Users/yuyix/Desktop/agent-swarm/src/swarm_orchestrator/runtime/supervisor_digest_gate.py)
- [docs/runtime/failure_recovery_contract.md](/mnt/c/Users/yuyix/Desktop/agent-swarm/docs/runtime/failure_recovery_contract.md)
- [docs/runtime/merge_gate_contract.md](/mnt/c/Users/yuyix/Desktop/agent-swarm/docs/runtime/merge_gate_contract.md)

## 运行角色（Runtime Role）

这条影响映射（impact map）说明当工作者校验（worker validation）失败、缺失或降级时，系统如何沿着受信任传播链（trust propagation chain）逐步失效，直到最终闸门（final gate）给出失败或阻断结论。

## 读取内容（Reads）

- 工作者校验报告（worker validation report）
- `worker_state.yaml` 中的信任状态与失败代码
- `artifact_lineage.yaml` 中的工件受信任状态
- `supervisor_digest.yaml`
- `merge_gate.yaml`

## 写入内容（Writes）

- 更新后的工作者信任状态（worker trust state）
- 下游阻断或失效标记（downstream blocked or invalidated markers）
- `merge_gate.yaml` 中的阻断理由
- `final_gate.yaml` 中的失败或阻断结论

## 依赖项（Depends On）

- 工作者校验（worker validation）
- 工件血缘（Artifact Lineage）
- 反应器摘要（reactor digest）
- 合并闸门（Merge Gate）
- 最终闸门（final gate）生成器

## 不变量（Invariants）

- 未通过校验的工作者输出不得提升为受信任工件（trusted artifacts）
- 上游信任失败必须能传播到下游依赖工作者
- 合并就绪性（merge readiness）不得绕过已记录的信任失败
- 最终闸门（final gate）必须反映完整的下游失效影响，而不是只反映单个工作者结果

## 变更影响（Impact If Changed）

- 失效链当前核心顺序为：
- 工作者校验（worker validation）
- 工件信任（artifact trust）
- 反应器摘要（reactor digest）
- 合并闸门（merge gate）
- 最终闸门（final gate）
- 任何一环语义变化都会影响“失败如何被观察、复用如何被禁止、最终运行如何被判定”

## 未知项（Unknowns）

- 未来是否会把“阻断（blocked）”与“失效（invalidated）”拆成两条独立影响链，而不是继续复用当前的统一失效传播视图。
