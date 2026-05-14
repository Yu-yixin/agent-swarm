# Real Codex Worker Validation

## Scope

Validated the Dockerized real-worker runtime on branch `feature/real-codex-worker-validation` at commit `83c1a37`.

Execution target:

```text
Supervisor -> Docker Runtime -> Codex Exec -> Artifact -> Exit -> Cleanup
```

Worker request:

```text
worker_id: W01
task_id: hello_validation
docker_image: agent-swarm-codex-runtime:local
prompt: Reply with exactly OK and nothing else.
artifact: agent_result.yaml
```

The runtime provided the machine-checkable contract file at:

```text
.swarm-runs/real-worker-validation/hello_validation/worker-runtime-contract.json
```

## Commands And Outputs

### Repository state before report commit

`git status --short --untracked-files=all`

```text
```

`git branch --show-current`

```text
feature/real-codex-worker-validation
```

`git log --oneline --decorate -n 10`

```text
83c1a37 (HEAD -> feature/real-codex-worker-validation) fix(runtime): resolve worker head from branch ref
7d2fec2 fix(runtime): validate rewritten worktrees from host git metadata
7a1277b test(runtime): refresh gitdir validation fixture
2a979a5 fix(runtime): stabilize docker git worktree validation path
2e09d60 test(runtime): add real worker validation matrix
f884734 feat(runtime): add structured worker result validation
5df9bbc feat(runtime): add real codex worker execution path
d197e98 (feature/real-codex-worker-hello-demo) fix(runtime): require usable codex auth mount
1978380 feat(runtime): support codex home auth mount
5c5a41b feat(runtime): add codex docker image scaffold
```

### Full unit suite

Command:

```bash
PYTHONPATH=src python3 -m unittest discover -s tests -v
```

Observed result:

```text
Ran 21 tests in 22.966s

OK
```

### Real Docker worker execution

Command:

```bash
PYTHONPATH=src python3 - <<'PY'
from pathlib import Path
from swarm_orchestrator.runtime import RealCodexWorkerRequest, RealCodexWorkerValidationRunner

repo = Path('/mnt/c/users/yuyix/desktop/agent-swarm').resolve()
request = RealCodexWorkerRequest(
    repo_path=repo,
    base_branch='feature/real-codex-worker-validation',
    docker_image='agent-swarm-codex-runtime:local',
    output_root=repo / '.swarm-runs' / 'real-worker-validation',
    prompt='Reply with exactly OK and nothing else.',
    timeout_seconds=180,
)
result = RealCodexWorkerValidationRunner().run(request)
print(result.validation_report_path)
print(result.ok)
print(result.failure_code.value if result.failure_code else 'None')
print(result.failure_reason)
PY
```

Observed result:

```text
/mnt/c/users/yuyix/desktop/agent-swarm/.swarm-runs/real-worker-validation/hello_validation/worker-result.json
True
None
None
```

### Cleanup verification

`docker ps --format '{{.Names}} {{.Status}} {{.Image}}'`

```text
goofy_burnell Up 28 hours node:22-bullseye
```

`git worktree list`

```text
/mnt/c/users/yuyix/desktop/agent-swarm                                   83c1a37 [feature/real-codex-worker-validation]
/mnt/c/Users/yuyix/Desktop/.agent-worktrees/W01-create-hello-world-file  304e5a7 [agent/W01-create-hello-world-file]
```

`find /mnt/c/users/yuyix/desktop/.agent-worktrees -name '*.tmp'`

```text
```

Notes:

```text
- No validation container remained after the run.
- The pre-existing W01-create-hello-world-file worktree is unrelated historical state from earlier work and was not modified by this validation.
```

## Artifacts

Worker result JSON:

```json
{
  "artifact_path": "/mnt/c/users/yuyix/desktop/agent-swarm/.swarm-runs/real-worker-validation/hello_validation/agent_result.yaml",
  "artifact_validation": {
    "error": null,
    "exists": true,
    "parsed": true,
    "payload": {
      "artifacts": [
        "agent_result.yaml"
      ],
      "commit_sha": "83c1a379fb18058b9e85d6bbbf7b0d88e16c5c45",
      "status": "success",
      "summary": "codex worker executed successfully",
      "task_id": "hello_validation",
      "worker_id": "W01"
    },
    "snapshot_path": "/mnt/c/users/yuyix/desktop/agent-swarm/.swarm-runs/real-worker-validation/hello_validation/agent_result.yaml"
  },
  "cleanup": {
    "auth_home_exists_after_cleanup": false,
    "docker_ps_output": "",
    "prompt_file_exists_after_cleanup": false,
    "root_git_status_output": "",
    "tmp_files_output": "",
    "worktree_exists_after_cleanup": false
  },
  "codex_exit_code": 0,
  "container_exit_code": 0,
  "failure_code": null,
  "failure_reason": null,
  "ok": true,
  "root_git_status_output": "",
  "task_id": "hello_validation",
  "validation_report_path": "/mnt/c/users/yuyix/desktop/agent-swarm/.swarm-runs/real-worker-validation/hello_validation/worker-result.json",
  "worker_commit_count": 0,
  "worker_git_status_output": "",
  "worker_head_sha": "83c1a379fb18058b9e85d6bbbf7b0d88e16c5c45",
  "worker_id": "W01"
}
```

Artifact snapshot:

```yaml
status: success
worker_id: W01
task_id: hello_validation
commit_sha: 83c1a379fb18058b9e85d6bbbf7b0d88e16c5c45
summary: codex worker executed successfully
artifacts:
  - agent_result.yaml
```

Lifecycle excerpt:

```json
{"event":"auth_home_prepared","message":"Prepared isolated writable CODEX_HOME copy."}
{"event":"worktree_created","message":"Created isolated worker worktree."}
{"event":"worktree_gitdir_rewritten","message":"Rewrote worktree .git pointer for container-visible paths."}
{"event":"prompt_written","message":"Worker prompt file prepared."}
{"event":"agent_started","message":"Launching Dockerized Codex worker."}
{"event":"agent_exited","message":"Dockerized Codex worker finished."}
{"event":"prompt_cleaned","message":"Removed transient prompt file."}
{"event":"worktree_gitdir_restored","message":"Restored host worktree .git pointer."}
{"event":"worktree_removed","message":"Removed worker worktree."}
{"event":"branch_removed","message":"Removed worker branch."}
{"event":"auth_home_removed","message":"Removed isolated writable CODEX_HOME copy."}
```

Stdout artifact:

```json
{"type":"thread.started","thread_id":"019e2753-9044-7ca0-88fc-1b2e0150e6b2"}
{"type":"turn.started"}
{"type":"item.completed","item":{"id":"item_0","type":"agent_message","text":"OK"}}
{"type":"turn.completed","usage":{"input_tokens":11009,"cached_input_tokens":9600,"output_tokens":16,"reasoning_output_tokens":9}}
```

Stderr artifact:

```text
Reading additional input from stdin...
```

Last message artifact:

```text
OK
```

## Validation Matrix

| Scenario | Expected | Evidence | Result |
| --- | --- | --- | --- |
| read-only mount | AUTH_FAILURE | `tests/test_runtime_validation.py::test_read_only_mount_reports_auth_failure` | PASS |
| writable mount without allow | AUTH_FAILURE | `tests/test_runtime_validation.py::test_writable_mount_without_allow_reports_auth_failure` | PASS |
| writable mount with allow | SUCCESS | `tests/test_runtime_validation.py::test_writable_mount_with_allow_succeeds` | PASS |
| missing artifact | ARTIFACT_MISSING | `tests/test_runtime_validation.py::test_missing_artifact_reports_artifact_missing` | PASS |
| dirty worktree | GIT_DIRTY | `tests/test_runtime_validation.py::test_dirty_worktree_reports_git_dirty` | PASS |
| codex non-zero exit | CODEX_EXEC_FAILURE | `tests/test_runtime_validation.py::test_codex_nonzero_reports_exec_failure` | PASS |
| container exits before codex code is written | CONTAINER_FAILURE | `tests/test_runtime_validation.py::test_container_failure_without_codex_exit_code_is_distinguished` | PASS |
| timeout | TIMEOUT | `tests/test_runtime_validation.py::test_timeout_is_distinguished` | PASS |

## Conclusion

Pass criteria achieved for this validation slice:

```text
real Docker worker executed successfully: yes
runtime emitted machine-readable artifact: yes
container exit code verified: yes
codex exit code verified: yes
cleanup guarantees verified: yes
root git tree clean after execution: yes
validation matrix covered required failure modes: yes
```

Known limits:

```text
- The validation worker intentionally does not mutate tracked repository files; worker_commit_count remains 0.
- The runtime wrapper emits agent_result.yaml after a successful Codex exit when the child does not write the artifact itself.
- Only one real worker was executed in this validation.
- Parallel real-worker scheduling was not validated here.
```
