# agent-swarm v1

`agent-swarm` is a local Python repository for deterministic, worktree-isolated agent orchestration. It also ships a governed cognition corpus that documents the runtime, constrains graph growth, and keeps runtime changes explainable.

The repository-level v1 target is `agent-swarm-v1.0.0`. The shipped Python package is `swarm-orchestrator` version `1.0.0`.

## What Ships

- Dry-run planning from a structured product request
- Deterministic task-split planning
- Validated execution flows for worktree-isolated workers
- Cognition governance and planner-driven fill contracts
- Runtime and cognition validation evidence under `reports/`

## Boundaries

This repository is not:

- a hosted platform
- autonomous end-to-end software delivery
- distributed execution
- semantic memory
- planner-trusted execution

Real Docker/Codex worker validation is part of the repository's validated path, but it is not the zero-config onboarding path.

## Supported Surfaces

### 1. Dry-Run Planner

Generate `planner_plan.yaml`, `planner_score.yaml`, and `review_required.yaml` from a product request without starting workers.

```bash
PYTHONPATH=src python3 -m swarm_orchestrator run \
  --request requests/product_request.example.yaml \
  --dry-run-planner
```

### 2. Task-Split Planning

Generate a deterministic split plan from a task-splitting input fixture or your own YAML input.

```bash
PYTHONPATH=src python3 -m swarm_orchestrator task-split-plan \
  --input tests/fixtures/task_splitting/runtime_task_splitting_demo.yaml
```

### 3. Validated Execution

Run a JSON orchestration spec through the worktree-isolated runtime.

```bash
PYTHONPATH=src python3 -m swarm_orchestrator run --spec path/to/spec.json --dry-run
```

`run --spec` reads fields such as `run_id`, `repo_path`, `base_branch`, `workers`, `dry_run`, `max_parallel_workers`, `output_root`, `allow_dirty_repo`, and `skip_repo_checks`.

## Quick Start

If your machine has `pip`, you can install the package in editable mode:

```bash
python3 -m pip install -e .
python3 -m swarm_orchestrator --help
```

If your machine does not ship `pip`, use `PYTHONPATH=src`:

```bash
PYTHONPATH=src python3 -m swarm_orchestrator --help
```

The full onboarding path lives in [QUICKSTART.md](QUICKSTART.md).

## Repository Map

- `src/swarm_orchestrator/`: Python package and CLI
- `tests/`: regression suite and contract coverage
- `docs/runtime/`: runtime contracts and Docker runtime notes
- `docs/governance/`: cognition governance contracts
- `agent-swarm-cognition/`: governed cognition corpus and validator
- `reports/runtime/`: runtime release evidence
- `reports/cognition/`: cognition planner and fill evidence
- `reports/release/`: v1 release-preparation artifacts

## Cognition Runtime And Governance

`agent-swarm-cognition/` is part of the shipped scope, but it is not newcomer-facing product documentation. It is the governed cognition layer used to:

- describe the runtime with stable notes and maps
- prevent uncontrolled graph growth
- enforce unresolved-link governance
- keep planner-driven cognition fill inside declared scope

See:

- [docs/architecture/system_overview.md](docs/architecture/system_overview.md)
- [docs/governance/graph_eligibility_contract.md](docs/governance/graph_eligibility_contract.md)
- [docs/governance/planner_driven_fill_contract.md](docs/governance/planner_driven_fill_contract.md)

## Validation Baseline

The release-preparation baseline used for v1 includes:

- governance validator pass
- cognition planner and fill tests pass
- graph regression wrapper tests pass
- full `python3 -m unittest discover -s tests -v` pass
- CLI smoke for dry-run planner and task-split planning pass

Recorded validation details live in [reports/release/release_validation.md](reports/release/release_validation.md).

## Release Status

The repository has been prepared for a v1 release candidate shape. Remaining maintainer-controlled publication steps are tracked in:

- [reports/release/v1_closeout.md](reports/release/v1_closeout.md)
- [release_notes_v1.md](release_notes_v1.md)
