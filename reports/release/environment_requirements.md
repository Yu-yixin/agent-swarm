# Environment Requirements

## Mandatory For Core v1 Validation

- `python3` 3.12+
- `git`
- `bash`
- `rg`
- `perl`
- `find`

You must run commands from the repository root.

## Python Invocation Notes

This repository supports two normal command styles:

1. editable install

```bash
python3 -m pip install -e .
python3 -m swarm_orchestrator --help
```

2. no-install local path

```bash
PYTHONPATH=src python3 -m swarm_orchestrator --help
```

The release-preparation machine did not have `python3 -m pip`, so the validated baseline used `PYTHONPATH=src`.

## Optional For Advanced Validation

- `docker`
- a runnable Codex-capable Docker image
- supported auth injection for Codex runtime validation

## Expected Core Commands

- `bash agent-swarm-cognition/scripts/validate_unresolved_node_governance.sh`
- `PYTHONPATH=src python3 -m unittest discover -s tests -v`
- `PYTHONPATH=src python3 -m swarm_orchestrator run --request requests/product_request.example.yaml --dry-run-planner`
- `PYTHONPATH=src python3 -m swarm_orchestrator task-split-plan --input tests/fixtures/task_splitting/runtime_task_splitting_demo.yaml`

## Known Limitations

- `python3 -m pip` may not exist on every machine
- real Docker/Codex validation is not the zero-config path
- some evidence-generation scripts rewrite tracked files and should be run in a disposable clone or worktree
- current planner-driven fill convergence means `run_cognition_batch.py --all` is not a mandatory green check when `remaining_targets: 0`

