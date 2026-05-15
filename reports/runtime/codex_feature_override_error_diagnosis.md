# Codex Docker Feature Override Error Diagnosis

## Date

- investigation date: `2026-05-15`
- branch: `fix/diagnose-codex-docker-feature-override`
- repo: `/mnt/c/Users/yuyix/Desktop/agent-swarm`

## Phase 0 Safety Snapshot

- initial `git status --short --untracked-files=all`: clean
- initial `docker ps -a`: one unrelated running container
  - container id: `e4078bea08e7`
  - image: `node:22-bullseye`
  - name: `goofy_burnell`
  - status: `Up 2 days`
- no container, cache, or worktree was deleted before evidence capture

## Phase 1 Runtime Evidence

### Baseline healthy worker

The latest healthy real-worker run was already present in:

- [.swarm-runs/real-worker-validation/hello_validation/docker-preflight.json](/mnt/c/Users/yuyix/Desktop/agent-swarm/.swarm-runs/real-worker-validation/hello_validation/docker-preflight.json:1)
- [.swarm-runs/real-worker-validation/hello_validation/worker-lifecycle.jsonl](/mnt/c/Users/yuyix/Desktop/agent-swarm/.swarm-runs/real-worker-validation/hello_validation/worker-lifecycle.jsonl:1)
- [.swarm-runs/real-worker-validation/hello_validation/worker-result.json](/mnt/c/Users/yuyix/Desktop/agent-swarm/.swarm-runs/real-worker-validation/hello_validation/worker-result.json:1)

Healthy launch shape on `2026-05-15T17:10:10Z`:

- container name: `swarm-hello_validation`
- worktree mount: `/mnt/c/Users/yuyix/Desktop/.agent-worktrees/demo-worker -> /desktop/.agent-worktrees/demo-worker`
- runtime mount: `/mnt/c/Users/yuyix/Desktop/agent-swarm/.swarm-runs/real-worker-validation/hello_validation -> /runtime`
- auth scratch mount: `/mnt/c/Users/yuyix/AppData/Local/Temp/codex-home-a920gguj -> /codex-home`
- repo git mount: `/mnt/c/Users/yuyix/Desktop/agent-swarm/.git -> /workspace/.git:ro`
- container `pwd`: `/desktop/.agent-worktrees/demo-worker`
- container `~/.codex`: absent, because runtime sets `HOME=/tmp`
- active Codex home inside container: `/codex-home`

This establishes that the orchestrator runtime itself uses `/codex-home`, not `~/.codex`, inside the worker container.

### Failure replay A: auth scratch deleted while container still alive

Captured artifacts:

- [.swarm-runs/feature-override-diagnosis/feature_override_probe_logs/probe-launch.json](/mnt/c/Users/yuyix/Desktop/agent-swarm/.swarm-runs/feature-override-diagnosis/feature_override_probe_logs/probe-launch.json:1)

Container snapshot before deletion:

- container id: `7ccca1fd3ac2fee29a19dfc047aa8adc80f9b8983e598890e8dde57a2a01ec89`
- container name: `swarm-feature_override_probe_logs`
- created: `2026-05-15T19:18:23Z`
- startup shape: detached `docker run` with the normal real-worker mounts plus an added `sleep 30`
- `docker inspect` `Mounts`:
  - `/mnt/c/Users/yuyix/Desktop/agent-swarm/.swarm-runs/feature-override-diagnosis/feature_override_probe_logs -> /runtime`
  - `/mnt/c/Users/yuyix/AppData/Local/Temp/codex-home-lox8fkl5 -> /codex-home`
  - `/mnt/c/Users/yuyix/Desktop/agent-swarm/.git -> /workspace/.git:ro`
  - `/mnt/c/Users/yuyix/Desktop/.agent-worktrees/feature-override-probe-logs -> /desktop/.agent-worktrees/feature-override-probe-logs`

Host-side deletion performed while container was sleeping:

- deleted path: `/mnt/c/Users/yuyix/AppData/Local/Temp/codex-home-lox8fkl5`
- `Test-Path` equivalent:
  - before: `yes`
  - after: `no`

Observed failure after container resumed:

- container exit: `Exited (1)`
- `docker logs`:

```text
WARNING: proceeding, even though we could not update PATH: CODEX_HOME points to "/codex-home", but that path does not exist
Error finding codex home: CODEX_HOME points to "/codex-home", but that path does not exist
```

- runtime side effects:
  - `codex-exit-code.txt`: `1`
  - `codex-last-message.txt`: missing
  - `agent_result.yaml`: missing

Conclusion from replay A:

- the failure actor is `codex`, not Docker daemon
- the orchestrator/runtime is still the upstream cause, because it is the layer that owns the lifetime of the host bind-mount source

### Failure replay B: worktree deleted before `codex exec`

Container snapshot:

- container id: `cca2a219b168d6708df02303d55e8db145e3fe7ad399593ad54fc5fd2c278f86`
- container name: `swarm-feature_override_probe_worktree_missing`
- launch shape: detached `docker run` with a two-stage sleep so shell finished `cd`, `git rev-parse`, and prompt read before `codex exec`

Host-side deletion performed mid-flight:

- deleted path: `/mnt/c/Users/yuyix/Desktop/.agent-worktrees/feature-override-probe-worktree-missing`

Observed failure:

- container exit: `Exited (1)`
- `docker logs`:

```text
Error: No such file or directory (os error 2)
```

- runtime side effects:
  - `codex-exit-code.txt`: `1`
  - `codex-last-message.txt`: missing
  - `agent_result.yaml`: missing

Conclusion from replay B:

- deleting the worktree bind-mount source while the container is still alive also reproduces the class of failure
- the raw error text varies by which mount source disappears

## Phase 2 Mount Lifetime Check

The replay evidence confirms the mount lifetime hypothesis.

- when `/codex-home` host source disappears after container start, the container keeps running long enough to reach `codex`, then fails because its configured Codex home no longer exists
- when the worktree host source disappears before `codex exec`, the container reaches a raw `os error 2`
- this is a runtime lifecycle ordering problem: cleanup can invalidate live bind mounts

Relevant host paths proven to be mount sources during replays:

- `/mnt/c/Users/yuyix/Desktop/.agent-worktrees/<worker>`
- `/mnt/c/Users/yuyix/Desktop/agent-swarm/.swarm-runs/.../<task>`
- `/mnt/c/Users/yuyix/AppData/Local/Temp/codex-home-*`
- `/mnt/c/Users/yuyix/Desktop/agent-swarm/.git`

## Phase 3 Codex Config Check

Checked files:

- `~/.codex/config.toml`
- recursive search under `~/.codex`
- repo search for `feature override`, `precedence`, `override`, and `experimental`

Findings:

- `~/.codex/config.toml` contains model selection and trusted-project entries only
- no dangling override or preference file path was found in repo config or host Codex config
- deleting only `/codex-home/config.toml` during a replay did not reproduce the target failure; the worker still completed successfully

Conclusion:

- the local config hypothesis is not the primary root cause in this repo
- the exact observed message is more consistent with Codex runtime config refresh encountering a missing path after mount invalidation

## Exact Error Provenance

The exact user-reported string exists in the local Codex binary:

- binary: `/mnt/c/Users/yuyix/.vscode/extensions/openai.chatgpt-26.513.21555-win32-x64/bin/linux-x86_64/codex`
- adjacent embedded source path from `strings` output:
  - `codex-rs/app-server/src/request_processors/config_processor.rs`

Relevant embedded strings found together:

- `failed to resolve feature override precedence:`
- `failed to rebuild user config for runtime refresh:`

This pins the exact phrase to the Codex app-server config-processing layer, not to Docker itself and not to this repo's Python orchestrator. The orchestrator is still the root upstream actor when it deletes the host path that Codex is about to resolve.

## Root Cause

Root cause: runtime lifecycle ordering in `RealCodexWorkerRuntime`.

- worker containers mount host worktree, runtime exchange directory, and writable auth scratch as bind mounts
- cleanup previously removed prompt/worktree/auth scratch unconditionally
- if cleanup runs while a worker container is still alive, Codex continues inside the container with host paths that have already been removed
- once those paths disappear, Codex emits whichever downstream file-resolution failure matches the missing path
  - missing `/codex-home`: `Error finding codex home ...`
  - missing worktree: raw `No such file or directory (os error 2)`
  - missing path during config refresh: can surface as `failed to resolve feature override precedence: No such file or directory`

The exact user-visible phrase is therefore a downstream Codex symptom. The actionable fix belongs in the orchestrator runtime: do not start a worker with missing mount sources, and never delete live mount sources while the container is still running.

## Fix Implemented

Changed files:

- [src/swarm_orchestrator/runtime/real_worker.py](/mnt/c/Users/yuyix/Desktop/agent-swarm/src/swarm_orchestrator/runtime/real_worker.py:1)
- [src/swarm_orchestrator/runtime/result_validation.py](/mnt/c/Users/yuyix/Desktop/agent-swarm/src/swarm_orchestrator/runtime/result_validation.py:1)
- [tests/test_prompt_handoff.py](/mnt/c/Users/yuyix/Desktop/agent-swarm/tests/test_prompt_handoff.py:1)
- [tests/test_container_worktree_mapping.py](/mnt/c/Users/yuyix/Desktop/agent-swarm/tests/test_container_worktree_mapping.py:1)

Behavioral changes:

- launch now preflights every bind-mount source before Docker preflight or container start
- launch failure now records:
  - `task_id`
  - `container_name`
  - `missing_path`
  - full mount list
- cleanup now checks Docker container state first
- if container is still running, cleanup is skipped and the runtime records a guard reason instead of deleting worktree, prompt, or auth scratch
- result validation now prefers that explicit cleanup-guard reason instead of a generic cleanup failure string

## Phase 6 Manual Replay After Fix

### Post-fix replay: missing mount source blocked before launch

Artifact:

- [.swarm-runs/feature-override-diagnosis/postfix_missing_mount_guard/postfix-missing-mount-guard.json](/mnt/c/Users/yuyix/Desktop/agent-swarm/.swarm-runs/feature-override-diagnosis/postfix_missing_mount_guard/postfix-missing-mount-guard.json:1)

Observed result:

- no container launch attempted
- error includes the missing path explicitly
- recorded `missing_mount_sources` and full `mounts` array in `docker-preflight.json`

### Post-fix replay: live container blocks cleanup

Artifact:

- [.swarm-runs/feature-override-diagnosis/postfix_cleanup_guard/postfix-cleanup-guard.json](/mnt/c/Users/yuyix/Desktop/agent-swarm/.swarm-runs/feature-override-diagnosis/postfix_cleanup_guard/postfix-cleanup-guard.json:1)

Observed result:

- a real detached Docker worker container was started
- calling `runtime.cleanup(launch)` while it was running left all mount sources intact
- recorded reason:

```text
Skipped cleanup because the Docker worker container is still running: task_id=postfix_cleanup_guard ...
```

- after forcibly stopping the container and calling cleanup again:
  - worktree removed: `true`
  - prompt removed: `true`
  - auth scratch removed: `true`

### Post-fix replay: healthy runtime path still works

Artifact:

- [.swarm-runs/feature-override-diagnosis/postfix_normal_runtime/postfix-normal-runtime-summary.json](/mnt/c/Users/yuyix/Desktop/agent-swarm/.swarm-runs/feature-override-diagnosis/postfix_normal_runtime/postfix-normal-runtime-summary.json:1)

Observed result:

- `container_exit_code=0`
- `codex_exit_code=0`
- `artifact_exists=true`
- cleanup removed worktree, prompt, and auth scratch

## Final Answer To The Original Questions

- 是否知道错误来自哪一层: yes
  - direct error emitter: Codex app-server config-processing layer
  - upstream root cause owner: orchestrator runtime lifecycle
- 是否知道缺失的具体路径: yes
  - reproduced with missing `/codex-home` source and missing worktree source
- 是否知道是谁删除/引用该路径: yes
  - the orchestrator runtime owns these host bind-mount sources and previously cleaned them up without confirming container exit
- 是否有测试覆盖: yes
- 是否真实 Docker replay 通过: yes
