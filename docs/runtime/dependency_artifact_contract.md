# Dependency Artifact Contract

`dependency-dag-v1` restricts downstream worker inputs to declared upstream artifact snapshots.

## Required Layout

```text
.artifacts/
  <run_id>/
    dependency_inputs/
      W02/
        W01/
          base_summary.yaml
      W04/
        W02/
          analysis_a.yaml
        W03/
          analysis_b.yaml
```

## Access Rules

- a worker may consume only artifacts listed in its `consumes` declaration
- consumed artifacts must originate from completed upstream workers only
- dependency inputs must be copied into a worker-specific snapshot directory
- dependency snapshots must be read-only after copy
- upstream worker artifacts remain immutable once published

## Isolation Rules

- workers must not read upstream worktrees directly
- workers must not read undeclared artifacts from `.artifacts/<run_id>/workers/`
- workers must not read other workers' runtime state
- workers must not mutate copied dependency artifacts
- shared mutable dependency directories are forbidden

## Validation Rules

- missing declared artifacts fail with `DECLARED_ARTIFACT_MISSING`
- undeclared artifact access fails with `UNDECLARED_ARTIFACT_ACCESS`
- dependency reads before upstream success fail with `DEPENDENCY_NOT_READY`
- symlink escape, path traversal, and direct worktree mounting are forbidden
