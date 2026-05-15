# Dependency DAG v1 Report

## Scope

This validation slice introduces explicit DAG scheduling, declared dependency artifact snapshots, reactor DAG summaries, and DAG-aware final-gate validation.

## Replay Command

Run:

```bash
scripts/run_dependency_dag_validation.sh
```

The replay performs:

```text
1. full unittest discovery
2. real Docker DAG execution for W01 -> W02/W03 -> W04
3. dependency snapshot verification
4. reactor DAG digest verification
5. final gate DAG verification
6. cleanup and git cleanliness checks
```

## Expected Evidence

The replay should emit:

```text
.artifacts/dependency_dag_validation/dependency_inputs/W02/W01/base_summary.yaml
.artifacts/dependency_dag_validation/reactor/supervisor_digest.yaml
.artifacts/dependency_dag_validation/supervisor/final_gate.yaml
.artifacts/dependency_dag_validation/supervisor/dag_execution_trace.yaml
.swarm-runs/dependency-dag-validation/supervisor-result.json
```

## Required Passing Signals

```text
passed=true
execution_layers=[[W01],[W02,W03],[W04]]
blocked_workers=0
failed_workers=0
git status --short --untracked-files=all is empty
```

## Matrix Source

Machine-readable expectations live in:

```text
reports/runtime/dependency_dag_validation_matrix.yaml
```
