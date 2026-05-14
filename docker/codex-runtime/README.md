# Codex Runtime Image Scaffold

This directory contains a minimal Docker runtime scaffold for real Codex worker execution.

## Included

- `git`
- `bash`
- Codex CLI installed from npm as `@openai/codex`
- default workdir `/workspace`

## Build

```bash
docker build -t agent-swarm-codex-runtime:local docker/codex-runtime
```

## Runtime Contract

Expected worker launch shape:

```bash
docker run --rm \
  -v "<host-project-parent>:/desktop" \
  -w "/desktop/.agent-worktrees/<worker>" \
  -e OPENAI_API_KEY \
  agent-swarm-codex-runtime:local \
  codex exec --skip-git-repo-check "{prompt}"
```

## Auth

Inject auth at runtime only. Do not bake secrets into the image.

Allowed variable names:

- `OPENAI_API_KEY`
- `OPENAI_ACCESS_TOKEN`
- `CODEX_API_KEY`
- `CODEX_AUTH_TOKEN`

Do not commit values for any of those variables.

## Verification

The built image should satisfy:

```bash
docker run --rm agent-swarm-codex-runtime:local which git
docker run --rm agent-swarm-codex-runtime:local git --version
docker run --rm agent-swarm-codex-runtime:local which codex
docker run --rm agent-swarm-codex-runtime:local codex --version
```
