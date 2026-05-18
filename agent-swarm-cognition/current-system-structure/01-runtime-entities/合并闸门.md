---
tags:
  - 运行时实体
---
# 合并闸门

主对象：当前已发布运行时（released runtime）中的合并闸门（Merge Gate）。

- `node_kind`: `entity`
- `status`: `current`

## 规范来源（Canonical Sources）

- [src/swarm_orchestrator/runtime/merge_gate.py](/mnt/c/Users/yuyix/Desktop/agent-swarm/src/swarm_orchestrator/runtime/merge_gate.py)
- [docs/runtime/merge_gate_contract.md](/mnt/c/Users/yuyix/Desktop/agent-swarm/docs/runtime/merge_gate_contract.md)
- [docs/runtime/failure_recovery_contract.md](/mnt/c/Users/yuyix/Desktop/agent-swarm/docs/runtime/failure_recovery_contract.md)

## 运行角色（Runtime Role）

合并闸门（Merge Gate）负责把每个工作者（worker）的提交状态、校验状态和基线一致性，压缩成可审计的合并就绪判定（merge readiness decision），并在满足严格条件时执行自动合并（auto-merge）。

## 读取内容（Reads）

- `run_state.yaml`
- `worker_state.yaml`
- 每个工作者的校验报告路径与提交元数据
- 当前分支、冻结基线引用（frozen base ref）与当前基线引用（current base ref）
- 工作区清理状态（workspace cleanliness）

## 写入内容（Writes）

- `merge_gate.yaml`
- `auto_merge_result.yaml`

## 依赖项（Depends On）

- 多工作者监督器（Multi-Worker Supervisor）生成的持久化运行时状态
- 干净 Git 状态不变量（Clean Git Tree Invariant）
- 冻结基线引用不变量（Frozen Base Ref Invariant）
- 工作者校验结果（worker validation outcome）与提交计数（commit count）

## 不变量（Invariants）

- 失败或阻断的工作者（failed or blocked workers）不得成为合并就绪（merge-ready）
- 合并闸门只读取已持久化运行时状态（persisted runtime state），不从瞬时输出重建真相
- 自动合并（auto-merge）只能在基线未漂移、工作区干净且模式安全时执行
- 每个产生产物的工作者（merge-producing worker）最多只能贡献一个待合并提交

## 变更影响（Impact If Changed）

- 会改变自动合并安全边界（auto-merge safety boundary）
- 会影响最终闸门（final gate）对合并状态的解释方式
- 会影响失败恢复（failure recovery）后哪些工作者可被视为已完成且可重用

## 未知项（Unknowns）

- 未来是否会把合并闸门（Merge Gate）从“提交级决策器”扩展为“分支级批量协调器”，还是继续保持当前的单提交约束模型。
