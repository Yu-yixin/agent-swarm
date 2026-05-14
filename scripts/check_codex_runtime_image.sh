#!/usr/bin/env bash
set -eu

IMAGE_NAME="${1:-agent-swarm-codex-runtime:local}"

echo "image=${IMAGE_NAME}"
docker run --rm "${IMAGE_NAME}" which git
docker run --rm "${IMAGE_NAME}" git --version
docker run --rm "${IMAGE_NAME}" which codex
docker run --rm "${IMAGE_NAME}" codex --version
