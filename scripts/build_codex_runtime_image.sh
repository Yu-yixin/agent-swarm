#!/usr/bin/env bash
set -eu

IMAGE_NAME="${1:-agent-swarm-codex-runtime:local}"

docker build -t "${IMAGE_NAME}" docker/codex-runtime
