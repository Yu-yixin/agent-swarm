# 多工作者执行流（Multi-Worker Execution Flow）

主对象：当前已发布运行时（released runtime）中的多工作者执行流（Multi-Worker Execution Flow）。

- `node_kind`: `flow`
- `status`: `current`

## 规范来源（Canonical Sources）

- [src/swarm_orchestrator/runtime/multi_worker.py](/mnt/c/Users/yuyix/Desktop/agent-swarm/src/swarm_orchestrator/runtime/multi_worker.py)
- [docs/runtime/multi_worker_contract.md](/mnt/c/Users/yuyix/Desktop/agent-swarm/docs/runtime/multi_worker_contract.md)
- [docs/runtime/dependency_dag_contract.md](/mnt/c/Users/yuyix/Desktop/agent-swarm/docs/runtime/dependency_dag_contract.md)
- [docs/runtime/artifact_bus_contract.md](/mnt/c/Users/yuyix/Desktop/agent-swarm/docs/runtime/artifact_bus_contract.md)
- [docs/runtime/merge_gate_contract.md](/mnt/c/Users/yuyix/Desktop/agent-swarm/docs/runtime/merge_gate_contract.md)

## 运行角色（Runtime Role）

这条执行流（flow）描述多工作者监督器（Multi-Worker Supervisor）如何冻结基线、按 DAG 分层执行工作者、收集工件、生成反应器摘要（reactor digest）、评估合并闸门（merge gate），并在最终闸门（final gate）处给出整个运行（run）的确定性结论。

## 读取内容（Reads）

- 工作者规范（worker specs）与依赖 DAG
- 冻结基线引用（frozen base ref）
- 请求参数中的自动合并模式（auto-merge mode）
- 工作者运行结果、校验报告与工件目录
- 清理校验结果（cleanup verification result）

## 写入内容（Writes）

- `run_state.yaml`
- `worker_state.yaml`
- `artifact_lineage.yaml`
- `dag_execution_trace.yaml`
- `supervisor_digest.yaml`
- `merge_gate.yaml`
- `auto_merge_result.yaml`
- `final_gate.yaml`

## 依赖项（Depends On）

- 依赖 DAG 校验（dependency DAG validation）
- 工件总线（Artifact Bus）完成工件收集与依赖暂存
- 工作者校验（worker validation）产生可信结果
- 反应器摘要生成（reactor digest generation）
- 合并闸门（Merge Gate）与最终闸门（final gate）生成器

## 不变量（Invariants）

- 下游工作者（downstream workers）只能在上游依赖满足时进入执行
- 失败或失信的工作者（failed or invalidated workers）必须传播阻断或失效影响
- 整个执行流必须围绕冻结基线引用（frozen base ref）保持一致
- 最终闸门（final gate）不得绕过中间持久化状态直接重构结论

## 变更影响（Impact If Changed）

- 会改变工件信任传播（artifact trust propagation）路径
- 会改变失败恢复（failure recovery）与重放复用（replay reuse）的判断基础
- 会改变合并闸门（merge gate）与最终闸门（final gate）的上游证据链

## 未知项（Unknowns）

- 未来发布是否会把当前串联的监督器阶段（supervisor stages）进一步拆成更细的持久化流节点，还是继续维持当前的监督器集中编排模型。
