#!/usr/bin/env bash
set -eu

: "${CODEX_DOCKER_IMAGE:?Set CODEX_DOCKER_IMAGE to the Docker image that contains git and codex.}"
: "${CODEX_HOST_MOUNT_ROOT:?Set CODEX_HOST_MOUNT_ROOT to the host path that contains the repo/worktree.}"
: "${CODEX_CONTAINER_MOUNT_ROOT:?Set CODEX_CONTAINER_MOUNT_ROOT to the matching in-container mount root.}"
: "${CODEX_CONTAINER_WORKDIR:?Set CODEX_CONTAINER_WORKDIR to the worker worktree path inside the container.}"

printf '%s\n' 'docker run --rm \'
printf '  -v "%s:%s" \\\n' "${CODEX_HOST_MOUNT_ROOT}" "${CODEX_CONTAINER_MOUNT_ROOT}"
if [ "${CODEX_USE_CHATGPT_LOGIN_MOUNT:-0}" = "1" ]; then
  CODEX_HOST_CODEX_HOME="${CODEX_HOST_CODEX_HOME:-$HOME/.codex}"
  printf '  -v "%s:/root/.codex:ro" \\\n' "${CODEX_HOST_CODEX_HOME}"
  if [ "${CODEX_ALLOW_CHATGPT_LOGIN_MOUNT:-0}" = "1" ]; then
    printf '%s\n' '  -e CODEX_ALLOW_CHATGPT_LOGIN_MOUNT=1 \'
  fi
fi
printf '  -w "%s" \\\n' "${CODEX_CONTAINER_WORKDIR}"
printf '%s\n' '  -e OPENAI_API_KEY \'
printf '  %s \\\n' "${CODEX_DOCKER_IMAGE}"
printf '%s\n' '  codex exec --skip-git-repo-check "{prompt}"'
