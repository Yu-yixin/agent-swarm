# Dependency DAG Contract

`dependency-dag-v1` introduces explicit worker dependency graphs for supervisor orchestration.

## Input Schema

```yaml
run_id: dependency_dag_validation

workers:
  -
    worker_id: W01
    task_id: produce_base
    depends_on: []
    produces:
      - base_summary.yaml
  -
    worker_id: W02
    task_id: consume_base_a
    depends_on:
      - W01
    consumes:
      -
        worker_id: W01
        artifact: base_summary.yaml
    produces:
      - analysis_a.yaml
  -
    worker_id: W03
    task_id: consume_base_b
    depends_on:
      - W01
    consumes:
      -
        worker_id: W01
        artifact: base_summary.yaml
    produces:
      - analysis_b.yaml
  -
    worker_id: W04
    task_id: aggregate_results
    depends_on:
      - W02
      - W03
    consumes:
      -
        worker_id: W02
        artifact: analysis_a.yaml
      -
        worker_id: W03
        artifact: analysis_b.yaml
    produces:
      - final_summary.yaml
```

## Required Invariants

- the worker dependency graph must be acyclic
- every `worker_id` must be unique within the run
- every `depends_on` reference must resolve to a declared worker
- every consumed artifact must be produced by the referenced upstream worker
- topological execution order must be computable before runtime launch
- invalid DAG input must fail before any worker starts

## Dependency Rules

- `depends_on` is the only allowed dependency declaration
- `consumes` is the only allowed artifact read declaration
- runtime dependency inference is forbidden
- implicit filesystem reads between workers are forbidden
- downstream execution is allowed only after all declared upstream workers complete successfully

## Failure Codes

- `DAG_CYCLE_DETECTED`
- `UPSTREAM_WORKER_FAILED`
- `DECLARED_ARTIFACT_MISSING`
- `UNDECLARED_ARTIFACT_ACCESS`
- `DEPENDENCY_NOT_READY`
- `INVALID_DAG_SCHEMA`

## Forbidden

- worker to worker filesystem access
- undeclared artifact reads
- circular dependencies
- runtime DAG mutation
- scheduler guesses about upstream completion
