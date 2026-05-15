# Real Worker Runtime Contract

## Scope

This contract defines the stable execution slice for the single real Docker worker validation path.

It governs:

- worker lifecycle
- prompt handoff
- exit and failure semantics
- cleanup guarantees

It does not expand runtime capabilities beyond the already validated path.

## Execution Topology

The runtime contract is:

```text
Supervisor
  -> real worker runtime preparation
    -> Docker preflight
      -> Docker container launch
        -> child Codex exec
          -> runtime artifact emission
            -> structured validation
              -> cleanup
```

Each stage must leave machine-readable evidence under the worker runtime output root.

## Worker Start Conditions

The runtime may start a real worker only if all conditions are true:

```text
- repo_path exists
- base_branch resolves in git
- Docker preflight is Docker-based and not blocked
- worker worktree path does not already exist
- worker branch does not already exist
- prompt text is non-empty
- CODEX_HOME scratch copy was created successfully
- worker runtime output root is writable
```

Required preparation artifacts:

```text
worker-lifecycle.jsonl
worker-runtime-contract.json
docker-preflight.json
prompt.txt
```

## Worker Completion Conditions

The runtime marks the worker as successful only if all of the following are true:

```text
- container_exit_code == 0
- codex_exit_code == 0
- agent_result.yaml exists
- agent_result.yaml parses successfully
- worker-result.json is written
- artifact required fields validate
- worker git status is clean
- root git status is clean
- cleanup verification passes
```

The success result contract is represented by:

```json
{
  "ok": true,
  "failure_code": null,
  "failure_reason": null,
  "codex_exit_code": 0,
  "container_exit_code": 0
}
```

## Failure States

The runtime must distinguish these deterministic failure codes:

```text
AUTH_FAILURE
CONTAINER_FAILURE
CODEX_EXEC_FAILURE
ARTIFACT_MISSING
ARTIFACT_INVALID
GIT_DIRTY
TIMEOUT
```

Semantics:

| Failure code | Meaning |
| --- | --- |
| `AUTH_FAILURE` | Docker preflight rejected auth visibility or auth mount usability |
| `CONTAINER_FAILURE` | Docker container failed before Codex reported a usable exit state, or cleanup left container/runtime debris |
| `CODEX_EXEC_FAILURE` | Docker ran but Codex returned a non-zero exit code |
| `ARTIFACT_MISSING` | required `agent_result.yaml` was not produced |
| `ARTIFACT_INVALID` | artifact exists but required schema/field validation failed |
| `GIT_DIRTY` | worker or root git tree is not clean at validation or cleanup time |
| `TIMEOUT` | the runtime exceeded `timeout_seconds` during child execution |

No generic “worker failed” result is allowed for this path.

## Timeout Semantics

Timeout is enforced at the Docker command invocation layer.

Rules:

```text
- timeout_seconds comes from RealCodexWorkerRequest
- on timeout, stdout and stderr captured so far are persisted
- lifecycle must record agent_timeout
- validation must return TIMEOUT
- cleanup must still run
```

## Lifecycle Contract

Lifecycle events are emitted to `worker-lifecycle.jsonl`.

Required success-path ordering:

```text
auth_home_prepared
worktree_created
worktree_gitdir_rewritten
prompt_written
agent_started
agent_exited
prompt_cleaned
worktree_gitdir_restored
worktree_removed
branch_removed
auth_home_removed
```

Failure-path rules:

```text
- preflight block must emit preflight_blocked
- timeout must emit agent_timeout before cleanup
- cleanup events must still be emitted when their underlying resource existed
```

## Prompt Handoff Contract

The prompt handoff is part of the runtime contract, not an implementation detail.

Rules:

```text
- the host materializes prompt text at worker_root/prompt.txt
- prompt.txt is mounted into the container under /runtime/prompt.txt
- the launch wrapper must read prompt.txt inside the container before invoking codex exec
- prompt encoding is UTF-8
- prompt.txt must be deleted during cleanup
- missing prompt file must fail deterministically before success can be reported
```

The validated wrapper also grants Codex explicit write access to `/runtime` via:

```text
--add-dir /runtime
```

## Worktree Contract

The runtime uses an isolated external worktree.

Rules:

```text
- base_branch is resolved to a frozen commit before the first worker launch
- every worker in the run is created from that same frozen commit, not a moving branch tip
- host worktree root: <repo_parent>/.agent-worktrees/<worker_dirname>
- worker branch name is isolated from base_branch
- worker .git pointer is rewritten for container-visible gitdir paths before launch
- worker .git pointer is restored before host worktree removal
- worker branch is deleted during cleanup
```

The current validated slice does not require the worker to create any git commits.

## Artifact Contract Summary

The runtime must emit both:

```text
agent_result.yaml
worker-result.json
```

`worker-result.json` is the authoritative structured validation result.

`agent_result.yaml` is the mandatory worker success artifact.

If Codex exits successfully without writing `agent_result.yaml`, the runtime wrapper may synthesize that artifact using the current worker HEAD SHA, worker/task identifiers, and the success summary. This fallback is allowed only after `codex_exit_code == 0`.

## Cleanup Contract

Cleanup is mandatory, including on failure paths.

Guaranteed removals:

```text
- worker worktree
- prompt.txt
- isolated writable CODEX_HOME scratch directory
- launched validation container
- transient branch created for the worker
```

Cleanup verification must prove:

```text
- worktree_exists_after_cleanup == false
- prompt_file_exists_after_cleanup == false
- auth_home_exists_after_cleanup == false
- docker_ps_output == ""
- tmp_files_output == ""
```

## Regression Intent

Any future change to this runtime path must preserve:

```text
single Docker child launch
deterministic artifact validation
deterministic failure codes
cleanup on all paths
machine-readable evidence
```
