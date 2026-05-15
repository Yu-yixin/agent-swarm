# Codex Docker Missing-Path Fix Closeout

## Summary

- closeout date: `2026-05-15`
- branch: `fix/diagnose-codex-docker-feature-override`
- primary diagnosis report: [codex_feature_override_error_diagnosis.md](/mnt/c/Users/yuyix/Desktop/agent-swarm/reports/runtime/codex_feature_override_error_diagnosis.md:1)
- scope: document closeout status for the Docker missing-path and runtime cleanup guard fix without changing runtime logic

## Root Cause

The root cause was runtime lifecycle ordering in the real Docker worker path.

- worker containers bind-mount the host worktree, runtime exchange directory, auth scratch directory, and repo git metadata
- the old cleanup path could remove prompt, worktree, or auth scratch before confirming that the worker container had exited
- once a live container lost one of those host bind-mount sources, Codex surfaced downstream file-resolution failures such as raw `os error 2`, missing `CODEX_HOME`, or the user-reported `failed to resolve feature override precedence: No such file or directory`

The exact user-visible `feature override precedence` string was traced to the Codex app-server config-processing layer, while the actionable upstream defect remained the orchestrator runtime cleanup order.

## Changed Files

Fix and test scope:

- `src/swarm_orchestrator/runtime/real_worker.py`
- `src/swarm_orchestrator/runtime/result_validation.py`
- `tests/test_container_worktree_mapping.py`
- `tests/test_prompt_handoff.py`

Supporting diagnosis artifact:

- `reports/runtime/codex_feature_override_error_diagnosis.md`

This closeout report adds:

- `reports/runtime/codex_docker_missing_path_closeout.md`

## Commits

Fix-series commits already on branch:

- `87b9917` `diagnose(runtime): capture codex docker missing-path evidence`
- `0ddb24e` `fix(runtime): guard worker cleanup against live containers`
- `f201540` `test(runtime): cover codex docker mount lifetime failures`

## Validation Commands

Commands rerun for closeout:

```text
PYTHONPATH=src python3 -m unittest discover -s tests -p 'test*.py'
docker ps -a --format '{{.Names}} {{.Status}}'
git status --short --untracked-files=all
```

Exact observed results before writing this closeout report:

### `PYTHONPATH=src python3 -m unittest discover -s tests -p 'test*.py'`

```text
..................................................................................................
----------------------------------------------------------------------
Ran 98 tests in 384.052s

OK
```

### `docker ps -a --format '{{.Names}} {{.Status}}'`

```text
goofy_burnell Up 2 days
```

### `git status --short --untracked-files=all`

```text
<empty output>
```

## Remaining Known Non-Blockers

- unrelated Docker container still present:
  - `goofy_burnell Up 2 days`
- unrelated prunable external worktree record still present:
  - `C:/Users/yuyix/Desktop/agent-swarm.worktrees/agents-fixcodex-docker-runtime-diagnosis`
- the closeout validation runner reports `GIT_DIRTY` if executed from a repo that is intentionally dirty during in-progress edits; this is expected contract behavior, not a regression in the runtime guard

## Final Git Status Target

The repo was clean when closeout verification began. This report is intended to be committed with:

```text
docs(runtime): close out codex docker missing-path fix
```

After that commit, the expected final command result is again:

```text
git status --short --untracked-files=all
<empty output>
```
