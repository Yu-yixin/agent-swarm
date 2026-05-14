# Runtime Validation Replay

## Purpose

This document defines the deterministic replay path for the hardened real worker runtime validation slice.

The replay path exists to prevent:

- undocumented “works on my machine” claims
- partial green runs being reported as full runtime proof
- future regressions hiding behind ad hoc command choices

## Single Replay Command

Use:

```bash
scripts/run_real_worker_validation.sh
```

The script performs:

```text
1. full unittest discovery
2. real Docker worker validation run
3. worker-result.json invariant checks
4. cleanup spot checks
5. final git cleanliness output
```

## Expected Preconditions

The replay expects:

```text
- Docker available on the host
- agent-swarm-codex-runtime:local built locally
- usable Codex auth available to the runtime path
- current branch clean before running the replay
```

## Required Passing Signals

The replay is successful only if all of the following are true:

```text
ok=true
codex_exit_code=0
container_exit_code=0
cleanup_worktree_exists=false
cleanup_prompt_exists=false
cleanup_auth_home_exists=false
cleanup_tmp_files_empty=true
git status --short --untracked-files=all is empty
```

Required emitted artifacts:

```text
.swarm-runs/real-worker-validation/hello_validation/worker-result.json
.swarm-runs/real-worker-validation/hello_validation/agent_result.yaml
.swarm-runs/real-worker-validation/hello_validation/worker-lifecycle.jsonl
.swarm-runs/real-worker-validation/hello_validation/worker-stdout.log
.swarm-runs/real-worker-validation/hello_validation/worker-stderr.log
```

## Failure Behavior

The replay script fails loudly when:

```text
- unittest discovery fails
- real worker validation returns ok=false
- codex_exit_code != 0
- container_exit_code != 0
- cleanup leaves leftovers behind
- invariant parsing fails
```

No partial success output should be interpreted as a validated runtime pass.

## Matrix Source

The replay cases are described in:

```text
reports/runtime/runtime_validation_matrix.yaml
```

That matrix is the machine-readable source of truth for the expected validation categories.
