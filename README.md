# Swarm Orchestration v1

Worktree-based orchestration foundation for deterministic, isolated, auditable engineering execution.

Repository and engineering start governance live in [GOVERNANCE.md](GOVERNANCE.md). That document is the single source of truth for the Repository Bootstrap Contract and the rule that feature work is forbidden before bootstrap completes.

Docker-based real Codex runtime setup is documented in [docs/runtime/codex_docker_runtime.md](docs/runtime/codex_docker_runtime.md).
The minimal image scaffold for that runtime lives in [docker/codex-runtime](docker/codex-runtime/README.md).

## Runtime Release Status

`parallel-execution-v1` is the current released runtime baseline.

- Release tag: `parallel-execution-v1`
- Release commit: `b4a83c3b09860175a74566ded75cb816b006d999`
- Primary branch: `main`
- Canonical release closeout: [reports/runtime/parallel_execution_v1_release_closeout.md](reports/runtime/parallel_execution_v1_release_closeout.md)
- Canonical validation matrix: [reports/runtime/recovery_validation_matrix.yaml](reports/runtime/recovery_validation_matrix.yaml)

The released baseline includes deterministic planner-driven same-layer parallel execution, Docker-backed dependency DAG validation, and repeated failure-recovery validation with suite-order isolation hardening.

## Included

- Standardized worker task entry artifacts
- Git worktree isolation per worker
- Explicit worker lifecycle state machine
- Adapter seam for Codex-backed workers
- Validation feedback routing
- Centralized worker event and status monitoring
- Dry-run orchestration validation
- Git cleanliness and branch discipline enforcement

## Quick Start

Create a run spec:

```json
{
  "run_id": "demo-run",
  "repo_path": "/absolute/path/to/repo",
  "base_branch": "main",
  "parallel_execution": true,
  "system_parallel_worker_limit": 4,
  "workers": [
    {
      "task_id": "worker-a",
      "title": "Implement API change",
      "prompt": "Apply the requested API change.",
      "target_paths": ["src/api.py"],
      "validation_commands": ["python -m unittest discover -s tests -v"]
    },
    {
      "task_id": "worker-b",
      "title": "Add tests",
      "prompt": "Write focused tests for the API change.",
      "depends_on": ["worker-a"],
      "target_paths": ["tests/test_api.py"],
      "validation_commands": ["python -m unittest discover -s tests -v"]
    }
  ]
}
```

Run a dry-run orchestration pass:

```bash
python -m swarm_orchestrator.cli run --spec demo-spec.json --dry-run
```

Artifacts are written to `.swarm-runs/<run_id>/` by default:

- `manifest.json`: replayable run summary
- `events.jsonl`: append-only event log
- `workers/<worker-id>/worker-task.json`: standardized task entry
- `workers/<worker-id>/validation-feedback.json`: validation routing output when checks fail

## Notes

- Real Codex execution is intentionally configuration-driven. The v1 foundation ships with a `CodexWorkerAdapter` abstraction and dry-run planning support, but non-dry-run Codex launches require an explicit command template matching your local Codex CLI contract.
- Git repo checks are enforced by default. The orchestrator validates repository cleanliness, base branch existence, worker dependency graph validity, and deterministic branch/worktree naming before launching work.
- Same-layer worker parallelism is planner-driven. `parallel_execution=true` enables concurrent execution within a planner-approved layer, while `system_parallel_worker_limit` remains a safety cap rather than a planning input.
