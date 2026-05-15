# Reactor Contract

The reactor is a read-and-summarize stage that converts per-worker artifacts into a single supervisor digest.

## Inputs

The reactor reads only:

```text
.artifacts/<run_id>/workers/*/*
```

Each worker directory must contain:

- `agent_result.yaml`
- `verification.yaml`
- `metrics.yaml`

## Output

The reactor writes:

```text
.artifacts/<run_id>/reactor/supervisor_digest.yaml
```

The reactor output must be deterministic for the same artifact set and must not mutate any worker-owned file.

## Allowed Actions

- read worker artifacts
- validate worker artifact schemas
- aggregate success and failure counts
- summarize deterministic failures
- aggregate duration and artifact-size metrics
- write `supervisor_digest.yaml`

## Forbidden Actions

- edit worker artifacts
- create commits
- run tests
- run Codex
- decide merge
- infer missing success from stdout or partial evidence

## Digest Schema v1

```yaml
digest_version: v1
run_id: <run_id>

workers:
  total: 3
  success: 3
  failed: 0

validation:
  all_artifacts_present: true
  all_artifacts_schema_valid: true
  all_workers_git_clean: true
  all_allowed_paths_only: true

metrics:
  total_duration_ms: 0
  max_worker_duration_ms: 0
  total_artifact_bytes: 0

risk_summary:
  high: 0
  medium: 0
  low: 0

failures: []

compressed_findings:
  - worker_id: W01
    finding: "worker completed successfully"

merge_readiness:
  ready: false
  reason:
    - "automatic merge is out of scope for reactor-artifact-bus-v1"
```

## Failure Semantics

If any required worker artifact is missing or invalid, the digest must record that failure explicitly and set:

- `validation.all_artifacts_present=false` when any required file is missing
- `validation.all_artifacts_schema_valid=false` when any required file is invalid
- `merge_readiness.ready=false`

The reactor must never invent missing fields or infer a successful worker from stdout alone.
