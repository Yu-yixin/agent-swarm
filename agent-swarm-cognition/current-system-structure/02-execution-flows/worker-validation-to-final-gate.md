# 工作者校验到最终闸门（Worker Validation To Final Gate）

主对象：从已校验运行时输出（validated runtime outputs）到 `final_gate.yaml` 的当前执行流。

- `node_kind`: `flow`
- `status`: `current`

## 规范来源（Canonical Sources）

- [src/swarm_orchestrator/runtime/result_validation.py](/mnt/c/Users/yuyix/Desktop/agent-swarm/src/swarm_orchestrator/runtime/result_validation.py)
- [src/swarm_orchestrator/reactor/digest.py](/mnt/c/Users/yuyix/Desktop/agent-swarm/src/swarm_orchestrator/reactor/digest.py)
- [src/swarm_orchestrator/runtime/merge_gate.py](/mnt/c/Users/yuyix/Desktop/agent-swarm/src/swarm_orchestrator/runtime/merge_gate.py)
- [src/swarm_orchestrator/runtime/supervisor_digest_gate.py](/mnt/c/Users/yuyix/Desktop/agent-swarm/src/swarm_orchestrator/runtime/supervisor_digest_gate.py)
- [docs/runtime/runtime_contract.md](/mnt/c/Users/yuyix/Desktop/agent-swarm/docs/runtime/runtime_contract.md)
- [docs/runtime/reactor_contract.md](/mnt/c/Users/yuyix/Desktop/agent-swarm/docs/runtime/reactor_contract.md)
- [docs/runtime/supervisor_digest_contract.md](/mnt/c/Users/yuyix/Desktop/agent-swarm/docs/runtime/supervisor_digest_contract.md)
- [docs/runtime/merge_gate_contract.md](/mnt/c/Users/yuyix/Desktop/agent-swarm/docs/runtime/merge_gate_contract.md)

## 运行角色（Runtime Role）

这条执行流（flow）负责把每个工作者（worker）的已校验运行时输出（validated runtime outputs）转换成反应器摘要（reactor summary）、合并就绪证据（merge readiness evidence），以及整个运行（run）的最终通过/失败闸门（final pass/fail gate）。

## 读取内容（Reads）

- `worker-result.json`
- `agent_result.yaml`
- `verification.yaml`
- `metrics.yaml`
- `dag_execution_trace.yaml`
- 冻结基线引用（frozen base ref）与当前基线引用（current base ref）
- 清理校验状态（cleanup verification state）

## 写入内容（Writes）

- 受信任或不受信任的工作者校验结果（worker validation outcome）
- `supervisor_digest.yaml`
- `merge_gate.yaml`
- `auto_merge_result.yaml`
- `final_gate.yaml`

## 依赖项（Depends On）

- 工作者运行时契约（worker runtime contract）产生有效工件（artifacts）
- 工件总线（artifact bus）正确收集必需的工作者文件（required worker files）
- 反应器（reactor）只读工作者拥有的工件（worker-owned artifacts），且不修改它们
- 合并闸门（merge gate）只依赖已持久化的运行时状态（persisted runtime state）
- 最终闸门（final gate）只消费反应器摘要（reactor digest）与清理检查（cleanup checks）

## 不变量（Invariants）

- 工作者成功（worker success）不得从 stdout 单独推断
- 缺失或无效的工作者工件（missing or invalid worker artifacts）必须阻断受信任提升（trusted promotion）
- 合并就绪性（merge readiness）必须在清理校验（cleanup verification）之后评估
- 当摘要（digest）或请求的自动合并状态（requested auto-merge state）无效时，最终闸门（final gate）必须确定性失败

## 变更影响（Impact If Changed）

- 工作者校验（worker validation）
- 工件信任（artifact trust）
- 反应器摘要（reactor digest）
- 合并就绪性（merge readiness）
- 最终闸门（final gate）

## 未知项（Unknowns）

- 未来运行时发布（runtime release）是否仍会把合并闸门（merge gate）与最终闸门（final gate）保持为两个独立的持久化工件（persisted artifacts），而不是收敛成单一闸门文件（gate file）。
