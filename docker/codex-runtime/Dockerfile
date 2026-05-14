FROM node:22-bullseye

ARG CODEX_NPM_PACKAGE=@openai/codex
ARG CODEX_VERSION=0.130.0

ENV DEBIAN_FRONTEND=noninteractive
ENV PATH=/usr/local/bin:$PATH
WORKDIR /workspace

RUN apt-get update \
    && apt-get install -y --no-install-recommends git ca-certificates bash \
    && rm -rf /var/lib/apt/lists/*

RUN npm install -g "${CODEX_NPM_PACKAGE}@${CODEX_VERSION}" \
    && codex --version \
    && git --version

CMD ["codex", "--version"]
