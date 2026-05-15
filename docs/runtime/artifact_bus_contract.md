# Artifact Bus Contract

`reactor-artifact-bus-v1` introduces a shared on-disk artifact bus for worker, reactor, and supervisor coordination.

## Required Layout

```text
.artifacts/
  <run_id>/
    workers/
      W01/
        agent_result.yaml
        verification.yaml
        metrics.yaml
      W02/
        agent_result.yaml
        verification.yaml
        metrics.yaml
    reactor/
      supervisor_digest.yaml
    supervisor/
      final_gate.yaml
```

All runtime outputs for a single orchestration run must stay inside `.artifacts/<run_id>/`.

## Ownership Rules

- worker owns `.artifacts/<run_id>/workers/<worker_id>/*`
- reactor owns `.artifacts/<run_id>/reactor/*`
- supervisor owns `.artifacts/<run_id>/supervisor/*`

## Forbidden Cross-Writes

- worker must not write reactor artifacts
- worker must not write supervisor artifacts
- reactor must not edit worker artifacts
- supervisor must not edit worker artifacts

## Required Invariants

- every worker gets a distinct artifact directory
- every required artifact file is present before the next stage reads it
- artifact targets must remain inside `.artifacts/<run_id>/`
- path traversal via `..`, absolute paths, or symlink escape must be rejected
- a worker must not overwrite another worker's artifact target

## Transport Role

The artifact bus is a transport and replay-evidence layer. It is not long-term memory, semantic storage, or worker-to-worker communication.
