# Next Stage

## Purpose

This document records deferred work after the v1 release freeze. It is intentionally narrow.

## Next-Stage Candidates

### Promote Accepted Dry-Run Plans Into Execution

The repository already supports dry-run planning and validated execution, but they remain separate user flows. A next-stage improvement is to promote an accepted dry-run planner output into execution without forcing users to restate the original request by hand.

### Improve Reproducible Docker Validation

The advanced Docker/Codex path is validated, but it still depends on environment-specific image and auth setup. The next stage can harden a more reproducible setup story without changing the v1 runtime architecture.

### Unify Release And Documentation Surface

The repository now has runtime evidence, cognition evidence, and release evidence. The next stage can reduce duplication and make the release surface easier to navigate without reworking the core runtime.

## Explicitly Deferred

The following are out of scope for v1 and remain deferred:

- distributed execution
- persistent semantic memory
- recursive swarm behavior
- semantic scheduling
- ontology expansion
- runtime architecture rewrite
- major feature expansion

