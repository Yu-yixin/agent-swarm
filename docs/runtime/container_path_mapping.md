# Container Path Mapping Contract

## Purpose

This document formalizes the host-to-container path invariants for the validated real worker runtime.

These mappings are critical because the validated path depends on:

- external git worktrees
- writable runtime artifact mounts
- a writable isolated CODEX_HOME scratch mount

## Required Host Paths

For a request shaped like:

```text
repo_path=/mnt/c/users/yuyix/desktop/agent-swarm
worker_dirname=demo-worker
```

the runtime derives:

```text
host repo path:      /mnt/c/users/yuyix/desktop/agent-swarm
host repo parent:    /mnt/c/users/yuyix/desktop
host worktree path:  /mnt/c/users/yuyix/desktop/.agent-worktrees/demo-worker
host runtime root:   /mnt/c/users/yuyix/desktop/agent-swarm/.swarm-runs/.../hello_validation
host auth scratch:   <tempdir>/codex-home-*
```

## Required Container Paths

The validated container-side contract is:

```text
workspace_path:         /workspace
desktop_path:           /desktop
container worktree:     /desktop/.agent-worktrees/demo-worker
runtime path:           /runtime
codex home path:        /codex-home
```

## Mount Invariants

The runtime must mount:

```text
- repo_path -> /workspace (read-only)
- repo_path.parent -> /desktop
- worker_root -> /runtime
- host_auth_home_path -> /codex-home
```

These mounts are required because:

```text
- /workspace supplies the canonical repo git metadata
- /desktop supplies the external worker worktree path
- /runtime supplies prompt and output artifact exchange
- /codex-home supplies isolated writable auth state
```

## Worktree Gitdir Rewrite Invariant

The worker worktree `.git` file cannot keep a host-only absolute gitdir path during container execution.

Before launch, the runtime rewrites:

```text
host .git pointer -> gitdir: /workspace/.git/worktrees/<worker_dirname>
```

After launch and before removal, the runtime restores the original host `.git` pointer.

This rewrite is part of the contract because the validated Docker path otherwise fails `git rev-parse HEAD` inside the container.

## Invalid Mapping Detection

The runtime and preflight must reject or fail deterministically when:

```text
- Docker workdir does not match the expected container worktree path
- /desktop does not expose the worker worktree path
- /runtime is not writable
- /codex-home is missing expected auth files
- git is missing inside the container
- the worktree .git mapping is not container-resolvable
```

Observable failure behavior:

```text
- Docker preflight blocked_reason is set for auth/runtime image/mount failures
- container or codex exit becomes CONTAINER_FAILURE or CODEX_EXEC_FAILURE for launch-time path failures
- artifact validation cannot report success unless the runtime path mapping supported artifact emission
```

## Prompt And Artifact Visibility

The mapping contract also guarantees:

```text
host worker_root/prompt.txt      <-> /runtime/prompt.txt
host worker_root/agent_result.yaml <-> /runtime/agent_result.yaml
host worker_root/codex-last-message.txt <-> /runtime/codex-last-message.txt
host worker_root/codex-exit-code.txt <-> /runtime/codex-exit-code.txt
```

No success result is valid if the runtime cannot see these files from both sides where required.

## Host Validation Source Of Truth

Because the worktree `.git` file is temporarily rewritten for container use, host-side validation must not rely on `git -C <worktree> ...` after launch.

Validated host-side sources of truth:

```text
- branch ref lookup from repo_path
- worker git status via:
  git --git-dir=<repo>/.git/worktrees/<worker_dirname> --work-tree=<host_worktree_path> status ...
```

This avoids false failures caused by reading the transient container-oriented `.git` pointer from the host.
