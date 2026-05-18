# 干净 Git 状态不变量（Clean Git Tree Invariant）

主对象：运行时治理中的干净 Git 状态不变量（Clean Git Tree Invariant）。

- `node_kind`: `invariant`
- `status`: `current`

## 规范来源（Canonical Sources）

- [GOVERNANCE.md](/mnt/c/Users/yuyix/Desktop/agent-swarm/GOVERNANCE.md)
- [src/swarm_orchestrator/worktree.py](/mnt/c/Users/yuyix/Desktop/agent-swarm/src/swarm_orchestrator/worktree.py)
- [src/swarm_orchestrator/runtime/merge_gate.py](/mnt/c/Users/yuyix/Desktop/agent-swarm/src/swarm_orchestrator/runtime/merge_gate.py)
- [docs/runtime/merge_gate_contract.md](/mnt/c/Users/yuyix/Desktop/agent-swarm/docs/runtime/merge_gate_contract.md)

## 运行角色（Runtime Role）

干净 Git 状态不变量（Clean Git Tree Invariant）约束运行开始前、工作树准备时和自动合并执行前的仓库状态，确保运行时判断建立在可审计、无隐藏本地漂移的代码基线上。

## 读取内容（Reads）

- `git status --short`
- 当前分支信息
- 基线分支与工作树状态
- 自动合并前的工作区修改状态

## 写入内容（Writes）

- 无专属状态文件；该不变量主要通过阻断运行、阻断工作树准备或阻断自动合并来产生治理效果

## 依赖项（Depends On）

- Git 仓库状态检查
- 工作树管理器（Worktree Manager）中的准备流程
- 合并闸门（Merge Gate）中的自动合并安全检查

## 不变量（Invariants）

- 在未显式允许例外前，脏工作区（dirty worktree）不得进入受治理运行（governed run）
- 自动合并（auto-merge）前必须再次确认工作区干净
- 本地未提交漂移不得被误当成运行时产出的一部分

## 变更影响（Impact If Changed）

- 会影响运行启动门槛与失败模式
- 会影响工作树隔离（worktree isolation）与自动合并安全性
- 会改变当前系统地图对“runtime truth 与本地状态分离”的解释边界

## 未知项（Unknowns）

- 未来是否会引入更细粒度的“允许但隔离”脏状态策略，还是继续保持当前的强约束模型。
