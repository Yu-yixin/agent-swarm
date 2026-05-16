# Planner Capability Validation Loop

## Problem

The swarm can execute pre-structured worker specs, but it does not yet accept a high-level product request and turn that request into a reviewable engineering plan before worker execution starts.

## Goal

Add a dry-run planner path that accepts `requests/product_request.example.yaml`, generates `planner_plan.yaml`, validates the plan contract, generates `planner_score.yaml`, and stops at a human review gate before any worker runs.

## Input Contract

The planner reads a YAML document rooted at `product_request`.

- `title` and `goal` must be non-empty strings.
- `user_story`, `must_have`, `out_of_scope`, `constraints`, and `expected_artifacts` must be non-empty string lists.
- `validation` must contain `commands`, `success_conditions`, and `failure_conditions`.

## Output Contract

The dry-run planner emits these artifacts under `.swarm-runs/<run_id>/`:

- `planner_plan.yaml`
- `planner_score.yaml`
- `review_required.yaml`

`planner_plan.yaml` contains a structured interpretation, task ownership boundaries, commit slices, and final validation. The contract validator enforces these rules:

- `final_validation.commands` must include `git status --short`
- every task must declare `owner`
- every task must declare `files_allowed`
- every task must declare `validation.commands`
- vague commit messages such as `update`, `fix stuff`, `changes`, and `misc` are rejected
- non-test file ownership cannot overlap across workers
- success conditions must stay yes/no checkable

`planner_score.yaml` evaluates:

- `goal_alignment`
- `scope_control`
- `file_boundary`
- `validation_quality`
- `rollback_safety`

The verdict is:

- `ACCEPT` when there is no `FAIL` and at most one `WARN`
- `REVISE` when there are no `FAIL` values and at most two `WARN` values
- `REJECT` when a hard contract problem remains, such as missing `git status --short`, vague commit messages, missing test coverage, or overlapping ownership

## Dry-Run Planner Behavior

Run the planner with:

```bash
python -m swarm_orchestrator.cli run \
  --request requests/product_request.example.yaml \
  --dry-run-planner
```

The command:

1. loads the product request
2. generates `planner_plan.yaml`
3. validates the planner contract
4. generates `planner_score.yaml`
5. writes `review_required.yaml`
6. prints `human_review_required=true`
7. stops before any worker execution

## Human Review Gate

`review_required.yaml` is the first promotion gate. The first version is not interactive; it only records that the plan is waiting for a human decision.

The review points are:

- goal understood correctly
- scope not inflated
- worker boundaries clear
- validation is yes/no
- rollback path exists

## Validation Commands

Use these commands to validate the capability:

```bash
python -m pytest tests/test_product_request.py
python -m pytest tests/test_planner_contract.py
python -m pytest tests/test_planner_score.py
python -m pytest tests/test_review_gate.py
python -m pytest
python -m swarm_orchestrator.cli run --request requests/product_request.example.yaml --dry-run-planner
git status --short --untracked-files=all
```

## Known Limitations

- 这不是无人值守自动开发
- `planner_score` 是启发式，不代表计划一定正确
- human review 仍然是 promotion gate
- dry-run planner 第一版不执行 worker
- generated file boundaries are heuristic and may need human adjustment before execution

## Next Step

The next increment should connect the human review decision to a follow-up execution path so that accepted plans can be promoted into worker-ready runtime specs without re-entering the request data.
