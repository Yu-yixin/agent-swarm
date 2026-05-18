# Quick Start

This quick start uses the zero-config local path first. It does not require Docker or Codex auth.

## Prerequisites

- `python3` 3.12+
- `git`
- repository cloned locally

Optional:

- `python3 -m pip` if you want an editable install

## Choose A Command Style

If `pip` is available:

```bash
python3 -m pip install -e .
python3 -m swarm_orchestrator --help
```

If `pip` is not available, run commands with `PYTHONPATH=src`:

```bash
PYTHONPATH=src python3 -m swarm_orchestrator --help
```

## 1. Run The Dry-Run Planner

```bash
PYTHONPATH=src python3 -m swarm_orchestrator run \
  --request requests/product_request.example.yaml \
  --dry-run-planner
```

Expected behavior:

- creates `planner_plan.yaml`
- creates `planner_score.yaml`
- creates `review_required.yaml`
- prints `human_review_required=true`
- does not start workers

## 2. Run The Task-Split Planner

```bash
PYTHONPATH=src python3 -m swarm_orchestrator task-split-plan \
  --input tests/fixtures/task_splitting/runtime_task_splitting_demo.yaml
```

Expected behavior:

- prints a deterministic split plan
- does not mutate the repository

## 3. Optional: Run A Dry Runtime Pass From A JSON Spec

```bash
PYTHONPATH=src python3 -m swarm_orchestrator run \
  --spec path/to/spec.json \
  --dry-run
```

The JSON spec must contain:

- `run_id`
- `repo_path`
- `base_branch`
- `workers`

Optional spec fields:

- `dry_run`
- `max_parallel_workers`
- `output_root`
- `allow_dirty_repo`
- `skip_repo_checks`

## 4. Optional: Run The Regression Suite

```bash
PYTHONPATH=src python3 -m unittest discover -s tests -v
```

## Advanced Runtime Setup

Docker-backed real worker validation is an advanced path. Use it only after the local path above is working.

Related docs:

- [docs/runtime/codex_docker_runtime.md](docs/runtime/codex_docker_runtime.md)
- [reports/release/environment_requirements.md](reports/release/environment_requirements.md)

