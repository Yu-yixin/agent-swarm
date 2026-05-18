# v1 Release Scope

## Objective

Freeze the current repository into a publishable, reproducible, and explainable v1 release candidate without adding new features or expanding ontology scope.

## Included In v1

### Core runtime

- `src/swarm_orchestrator/cli.py`
- `src/swarm_orchestrator/orchestrator.py`
- `src/swarm_orchestrator/worktree.py`
- `src/swarm_orchestrator/validation.py`
- `src/swarm_orchestrator/runtime/`
- `src/swarm_orchestrator/adapters/`
- `src/swarm_orchestrator/contracts/`
- `src/swarm_orchestrator/reactor/`

### Governance and planner surfaces

- `src/swarm_orchestrator/planner_contract.py`
- `src/swarm_orchestrator/planner_score.py`
- `src/swarm_orchestrator/product_request.py`
- `src/swarm_orchestrator/review_gate.py`
- `src/swarm_orchestrator/cognition_planner.py`
- `src/swarm_orchestrator/cognition_fill.py`
- `docs/governance/`
- `agent-swarm-cognition/`

### Validation and evidence

- `tests/`
- selected tracked evidence in `reports/runtime/`
- tracked cognition evidence in `reports/cognition/`
- release-preparation artifacts in `reports/release/`

## Excluded From v1 Scope

- untracked runtime output under `.swarm-runs/`
- untracked dependency output under `.artifacts/`
- local editor state such as `agent-swarm-cognition/.obsidian/`
- local app build residue under `apps/daily-planner-v1/.next/`
- package and interpreter caches such as `__pycache__/`

## Experimental Or Non-Release Material

- `apps/daily-planner-v1/` is not part of the shipped runtime surface
- `docs/practice_projects.md` is contextual reference, not a release entrypoint
- superseded runtime reports remain historical evidence, not current truth sources

## Release Answers

### What is v1 core?

The v1 core is the combination of deterministic orchestration, planner-driven execution surfaces, governed cognition planning/fill, and the validation suite that proves those behaviors.

### What is experimental?

Practice-project residue, local build outputs, and historical internal diagnostics are outside the release surface.

### What cannot enter release?

- local absolute paths
- local credentials or auth material
- untracked caches and runtime output
- uncontrolled ontology or cognition graph growth

### What must be archived instead of presented as current?

Historical closeouts, self-reviews, retry notes, and diagnostics that no longer represent the canonical runtime baseline.

