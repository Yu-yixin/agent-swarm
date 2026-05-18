# Security Policy

## Supported Scope

Security-sensitive areas for this repository include:

- git cleanliness and worktree isolation
- worker execution boundaries
- artifact ownership and trust-state handling
- Docker/Codex runtime auth injection paths
- cognition governance validation that prevents unsafe graph pollution

## Reporting A Vulnerability

Please do not open public issues for unpatched vulnerabilities.

Instead, send maintainers:

- a description of the issue
- affected files or commands
- reproduction steps
- impact assessment
- suggested mitigation, if known

## Handling Expectations

Maintainers should:

- acknowledge receipt
- reproduce the report
- classify severity
- prepare a fix or mitigation
- document any user-facing operational impact

## Secrets Handling

Do not commit:

- API keys
- auth tokens
- `.env` files
- private keys
- raw runtime logs that may contain credentials

