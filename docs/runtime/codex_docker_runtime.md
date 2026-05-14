# Codex Docker Runtime Spec

This document defines a Docker runtime contract for real Codex worker execution.

It does not change orchestration behavior. It describes how to configure a Docker image and launch shape so the existing Docker Codex preflight can pass.

## Goal

Provide a container runtime that includes:

- `git`
- `codex`
- required auth/env injection
- a mounted project or worktree path
- a safe working directory inside the mounted tree

No secret values should ever be committed to this repository.

## Current Preflight Contract

The current preflight verifies all of the following before real Codex execution:

1. Docker CLI is available on the host
2. the command template is Docker-based
3. the configured image is present and runnable
4. the container workdir is mounted correctly
5. `git` exists inside the container
6. `codex` exists inside the container
7. at least one supported auth source is visible inside the container

Supported auth/env variable names:

- `OPENAI_API_KEY`
- `OPENAI_ACCESS_TOKEN`
- `CODEX_API_KEY`
- `CODEX_AUTH_TOKEN`

Optional ChatGPT login mount recognized by preflight:

```bash
-v "$HOME/.codex:/root/.codex:ro"
```

The current preflight can distinguish:

- API-key style auth injected through environment variables
- `chatgpt_login_mount_visible`
- `chatgpt_login_mount_writable`
- `chatgpt_login_exec_usable`

The preflight intentionally does not accept a direct-host `codex exec` fallback.

## Recommended Image Options

There are two safe ways to satisfy the runtime contract.

### Option 1: Bake Codex into an Image

Build an image that installs both `git` and the Codex CLI.

Example approach:

1. start from a Debian/Ubuntu/Node base image
2. install `git`
3. install the Codex CLI using your approved internal installation method
4. set a neutral default workdir such as `/workspace`
5. do not bake secrets into the image

This repository does not hardcode a Codex installation command because the supported installation source may vary by environment.

### Option 2: Mount a Trusted Codex Binary

If your environment already provides a trusted Codex CLI binary on the host, you may mount that binary or its containing directory into the container and place it on `PATH`.

Example shape:

```bash
docker run --rm \
  -v "$HOST_PROJECT_ROOT:/workspace" \
  -v "$HOST_CODEX_BIN_DIR:/opt/codex-bin:ro" \
  -w /workspace \
  -e OPENAI_API_KEY \
  -e PATH="/opt/codex-bin:$PATH" \
  <codex-runtime-image> \
  bash -lc 'git --version && codex --version'
```

This avoids committing any Codex installation artifact into the repository.

## Required Mount Contract

The mounted path must include the actual worker worktree path used by the orchestrator.

If worker worktrees live inside the repository root, mounting the repository root is enough.

If worker worktrees live outside the repository root, mount the parent directory that contains both:

- the repository root
- the external worker worktree root

Example:

```text
host repo:      /mnt/c/Users/yuyix/Desktop/agent-swarm
host worktrees: /mnt/c/Users/yuyix/Desktop/.agent-worktrees
required mount: /mnt/c/Users/yuyix/Desktop:/desktop
```

With that layout, a safe container workdir for a worker is:

```text
/desktop/.agent-worktrees/<worker-id>
```

## Safe Working Directory Rules

The container `-w` or `--workdir` must point to the worker worktree, not an unrelated directory.

The workdir must:

- exist inside the mounted path
- be writable by the container user
- contain the worker git checkout

Examples:

```bash
-w /workspace
-w /desktop/.agent-worktrees/W01-create-hello-world-file
```

## Auth Injection Contract

Inject auth at runtime only.

Allowed patterns:

- `-e OPENAI_API_KEY`
- `-e OPENAI_ACCESS_TOKEN`
- `-e CODEX_API_KEY`
- `-e CODEX_AUTH_TOKEN`
- `--env-file /safe/local/path/to/runtime.env`
- `-v "$HOME/.codex:/root/.codex:ro"`

Optional explicit opt-in for writable login-state auth:

- `-e CODEX_ALLOW_CHATGPT_LOGIN_MOUNT=1`

Forbidden patterns:

- committing real secret values into repo files
- hardcoding tokens in scripts
- baking credentials into the Docker image
- storing secrets in `README.md`, docs, tests, or source control

Example safe launch:

```bash
docker run --rm \
  -v "$HOST_DESKTOP_ROOT:/desktop" \
  -v "$HOME/.codex:/root/.codex:ro" \
  -w "/desktop/.agent-worktrees/W01-create-hello-world-file" \
  -e OPENAI_API_KEY \
  <codex-runtime-image> \
  codex exec --skip-git-repo-check "Create hello world"
```

Important note:

On this machine, a read-only `~/.codex` mount is detectable by preflight, and `codex --version` works with that mount, but an authenticated `codex exec` currently fails because the CLI attempts to write inside `/root/.codex`. That means:

- `chatgpt_login_mount_visible`: yes
- `chatgpt_login_mount_writable`: no
- `chatgpt_login_exec_usable`: no

A safe read-only mount is therefore insufficient on this machine and must remain `BLOCKED` unless API-key auth is present.

If you choose to use mounted ChatGPT login state instead of API-key auth, preflight only clears it when the mount is both writable and explicitly allowed with:

```bash
-e CODEX_ALLOW_CHATGPT_LOGIN_MOUNT=1
```

## Example Command Template

The orchestrator command template should follow this shape:

```bash
docker run --rm \
  -v "<host_mount_root>:<container_mount_root>" \
  -v "$HOME/.codex:/root/.codex:ro" \
  -w "<container_worker_worktree_path>" \
  -e OPENAI_API_KEY \
  <codex_runtime_image> \
  codex exec --skip-git-repo-check "{prompt}"
```

Example using a Desktop-level mount:

```bash
docker run --rm \
  -v "/mnt/c/Users/yuyix/Desktop:/desktop" \
  -v "$HOME/.codex:/root/.codex:ro" \
  -w "/desktop/.agent-worktrees/W01-create-hello-world-file" \
  -e OPENAI_API_KEY \
  my-codex-runtime:latest \
  codex exec --skip-git-repo-check "{prompt}"
```

## Expected Preflight Outcomes

### Current local example with `node:22-bullseye`

Expected result:

- Docker available: yes
- image configured: yes
- mount verified: yes
- `git` in container: yes
- `codex` in container: no
- auth/env in container: no
- result: `BLOCKED`

### Properly configured Codex runtime image

Expected result:

- Docker available: yes
- image configured: yes
- mount verified: yes
- `git` in container: yes
- `codex` in container: yes
- auth/env or ChatGPT login mount in container: yes
- result: preflight passes

## No-Secrets Rules

Do not commit:

- `.env`
- `.env.*`
- API keys
- access tokens
- copied credential files
- exported shell histories
- raw runtime logs containing secrets

Keep all secret material outside the repository and inject it only at container launch time.
