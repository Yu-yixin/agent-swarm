#!/usr/bin/env bash
set -eu

: "${CODEX_DOCKER_IMAGE:?Set CODEX_DOCKER_IMAGE to the Docker image that contains git and codex.}"
: "${CODEX_HOST_MOUNT_ROOT:?Set CODEX_HOST_MOUNT_ROOT to the host path that contains the repo/worktree.}"
: "${CODEX_CONTAINER_MOUNT_ROOT:?Set CODEX_CONTAINER_MOUNT_ROOT to the matching in-container mount root.}"
: "${CODEX_CONTAINER_WORKDIR:?Set CODEX_CONTAINER_WORKDIR to the worker worktree path inside the container.}"

cat <<EOF
docker run --rm \\
  -v "${CODEX_HOST_MOUNT_ROOT}:${CODEX_CONTAINER_MOUNT_ROOT}" \\
  -w "${CODEX_CONTAINER_WORKDIR}" \\
  -e OPENAI_API_KEY \\
  ${CODEX_DOCKER_IMAGE} \\
  codex exec --skip-git-repo-check "{prompt}"
EOF
