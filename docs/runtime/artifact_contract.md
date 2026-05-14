# Real Worker Artifact Contract

## Scope

This document locks the artifact schemas for the validated real worker runtime path.

The runtime emits two required artifacts:

```text
agent_result.yaml
worker-result.json
```

## `agent_result.yaml`

Purpose:

```text
worker-level success artifact exchanged between child execution and runtime validation
```

Location:

```text
<worker_root>/agent_result.yaml
```

Required fields:

| Field | Required | Nullable | Meaning |
| --- | --- | --- | --- |
| `status` | yes | no | must be `success` for a successful worker |
| `worker_id` | yes | no | must match request worker_id |
| `task_id` | yes | no | must match request task_id |
| `commit_sha` | yes | no | must match the worker branch HEAD ref at validation time |
| `summary` | yes | no | concise success summary |
| `artifacts` | yes | no | YAML list that must include `agent_result.yaml` |

Success example:

```yaml
status: success
worker_id: W01
task_id: hello_validation
commit_sha: 83c1a379fb18058b9e85d6bbbf7b0d88e16c5c45
summary: codex worker executed successfully
artifacts:
  - agent_result.yaml
```

Invalid conditions:

```text
- missing required field
- status != success
- worker_id mismatch
- task_id mismatch
- commit_sha mismatch
- artifacts missing or does not include agent_result.yaml
- invalid YAML shape
```

Invalid artifact outcomes must map to:

```text
ARTIFACT_MISSING
ARTIFACT_INVALID
```

## `worker-result.json`

Purpose:

```text
runtime-level structured validation output and source of truth for pass/fail state
```

Location:

```text
<worker_root>/worker-result.json
```

Required top-level keys:

| Field | Required | Nullable | Meaning |
| --- | --- | --- | --- |
| `ok` | yes | no | overall runtime validation outcome |
| `failure_code` | yes | yes | null on success, otherwise one of the runtime failure codes |
| `failure_reason` | yes | yes | human-readable deterministic explanation |
| `worker_id` | yes | no | request worker_id |
| `task_id` | yes | no | request task_id |
| `artifact_path` | yes | no | resolved path to `agent_result.yaml` |
| `artifact_validation` | yes | no | nested validation result |
| `worker_head_sha` | yes | yes | resolved worker branch HEAD |
| `worker_commit_count` | yes | yes | commits ahead of base branch |
| `worker_git_status_output` | yes | no | captured git status output |
| `root_git_status_output` | yes | no | captured root repo git status output |
| `container_exit_code` | yes | yes | Docker process exit code |
| `codex_exit_code` | yes | yes | child Codex exit code |
| `cleanup` | yes | no | nested cleanup verification summary |
| `validation_report_path` | yes | no | self path for the JSON report |

Nested `artifact_validation` keys:

```text
exists
parsed
payload
error
snapshot_path
```

Nested `cleanup` keys:

```text
docker_ps_output
root_git_status_output
worktree_exists_after_cleanup
prompt_file_exists_after_cleanup
auth_home_exists_after_cleanup
tmp_files_output
```

## Exit Code Interpretation

The runtime interprets codes as follows:

```text
container_exit_code == 0 and codex_exit_code == 0
-> may proceed to artifact and cleanup validation

container_exit_code != 0 and codex_exit_code is null
-> CONTAINER_FAILURE

codex_exit_code != 0
-> CODEX_EXEC_FAILURE
```

Exit codes alone are never sufficient for success.

Success requires:

```text
exit codes correct
artifact valid
git clean
cleanup clean
```

## Nullability Rules

Allowed nulls on success:

```text
failure_code
failure_reason
```

Allowed nulls on failure when not derivable:

```text
worker_head_sha
worker_commit_count
container_exit_code
codex_exit_code
```

No artifact contract should require guessing absent values.

## Fallback Artifact Emission

If the child Codex process exits successfully but does not write `agent_result.yaml`, the runtime wrapper may write the success artifact itself using:

```text
- request worker_id
- request task_id
- current worker HEAD SHA resolved before Codex launch
- fixed success summary
- artifacts list containing agent_result.yaml
```

This fallback is valid only when:

```text
codex_exit_code == 0
container_exit_code == 0
```

It is not allowed on failed runs.
