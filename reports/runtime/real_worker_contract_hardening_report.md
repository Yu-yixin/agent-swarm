# Real Worker Contract Hardening Report

## Summary

This report captures the contract-hardening phase for the validated real worker runtime slice.

Working branch during validation:

```text
feature/real-worker-contract-hardening
```

Previously validated baseline reference:

```text
feature/real-codex-worker-validation
proof report commit: 45349f9ee52493e5c4955785af5a7e511acd9b60
```

Hardened runtime baseline before this report commit:

```text
678a25dda947f32ef80a72aef5753c82fa83294a
fix(runtime): anchor replay script git commands
```

## Commit Group

Hardening lineage produced in this phase:

```text
678a25d fix(runtime): anchor replay script git commands
7ac0c4b chore(runtime): add deterministic validation replay pipeline
1bb9b19 test(runtime): lock runtime regression invariants
3e034bf fix(runtime): enforce prompt handoff presence
be61ff8 docs(runtime): formalize real worker runtime contract
2ce2c24 docs(runtime): freeze validated real worker baseline
```

## Deliverables

Added or updated in this phase:

```text
docs/runtime/real_worker_validation_baseline.md
docs/runtime/runtime_contract.md
docs/runtime/container_path_mapping.md
docs/runtime/artifact_contract.md
docs/runtime/validation_replay.md
reports/runtime/runtime_validation_matrix.yaml
scripts/run_real_worker_validation.sh
tests/test_runtime_contract.py
tests/test_cleanup_invariants.py
tests/test_prompt_handoff.py
tests/test_container_worktree_mapping.py
tests/runtime_test_support.py
```

## Verification Commands

Replay command:

```bash
scripts/run_real_worker_validation.sh
```

Direct cleanliness and branch inspection commands used around the replay:

```bash
git status --short --untracked-files=all
git branch --show-current
git log --oneline --decorate -n 14
docker ps --format '{{.Names}} {{.Status}} {{.Image}}'
git -C /mnt/c/Users/yuyix/Desktop/agent-swarm worktree list
find /mnt/c/Users/yuyix/Desktop/.agent-worktrees -name '*.tmp'
```

## Replay Output

`scripts/run_real_worker_validation.sh`

```text
repo_root=/mnt/c/Users/yuyix/Desktop/agent-swarm
branch=feature/real-worker-contract-hardening
output_root=/mnt/c/Users/yuyix/Desktop/agent-swarm/.swarm-runs/real-worker-validation
== unit tests ==
Ran 34 tests in 44.407s

OK
== real worker validation ==
worker_result_json=/mnt/c/Users/yuyix/Desktop/agent-swarm/.swarm-runs/real-worker-validation/hello_validation/worker-result.json
agent_result_yaml=/mnt/c/Users/yuyix/Desktop/agent-swarm/.swarm-runs/real-worker-validation/hello_validation/agent_result.yaml
== invariant summary ==
ok=true
codex_exit_code=0
container_exit_code=0
artifact_path=/mnt/c/Users/yuyix/Desktop/agent-swarm/.swarm-runs/real-worker-validation/hello_validation/agent_result.yaml
worker_result_path=/mnt/c/Users/yuyix/Desktop/agent-swarm/.swarm-runs/real-worker-validation/hello_validation/worker-result.json
worker_head_sha=678a25dda947f32ef80a72aef5753c82fa83294a
cleanup_worktree_exists=false
cleanup_prompt_exists=false
cleanup_auth_home_exists=false
cleanup_tmp_files_empty=true
== cleanup checks ==
goofy_burnell Up 28 hours node:22-bullseye
/mnt/c/Users/yuyix/Desktop/agent-swarm                                   678a25d [feature/real-worker-contract-hardening]
/mnt/c/Users/yuyix/Desktop/.agent-worktrees/W01-create-hello-world-file  304e5a7 [agent/W01-create-hello-world-file]
== git cleanliness ==
```

Notes:

```text
- The unrelated historical worktree W01-create-hello-world-file remained present but was not touched by the replay.
- The replay's own worker worktree was created and removed successfully.
```

## Runtime Evidence

`worker-result.json`

```json
{
  "artifact_path": "/mnt/c/Users/yuyix/Desktop/agent-swarm/.swarm-runs/real-worker-validation/hello_validation/agent_result.yaml",
  "artifact_validation": {
    "error": null,
    "exists": true,
    "parsed": true,
    "payload": {
      "artifacts": [
        "agent_result.yaml"
      ],
      "commit_sha": "678a25dda947f32ef80a72aef5753c82fa83294a",
      "status": "success",
      "summary": "codex worker executed successfully",
      "task_id": "hello_validation",
      "worker_id": "W01"
    },
    "snapshot_path": "/mnt/c/Users/yuyix/Desktop/agent-swarm/.swarm-runs/real-worker-validation/hello_validation/agent_result.yaml"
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
  "validation_report_path": "/mnt/c/Users/yuyix/Desktop/agent-swarm/.swarm-runs/real-worker-validation/hello_validation/worker-result.json",
  "worker_commit_count": 0,
  "worker_git_status_output": "",
  "worker_head_sha": "678a25dda947f32ef80a72aef5753c82fa83294a",
  "worker_id": "W01"
}
```

`agent_result.yaml`

```yaml
status: success
worker_id: W01
task_id: hello_validation
commit_sha: 678a25dda947f32ef80a72aef5753c82fa83294a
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
{"type":"thread.started","thread_id":"019e2763-3cc9-7b30-98e1-78d7eb5454cf"}
{"type":"turn.started"}
{"type":"item.completed","item":{"id":"item_0","type":"agent_message","text":"OK"}}
{"type":"turn.completed","usage":{"input_tokens":11009,"cached_input_tokens":9600,"output_tokens":23,"reasoning_output_tokens":16}}
```

Stderr artifact:

```text
Reading additional input from stdin...
```

Last message:

```text
OK
```

## Hardening Outcomes

Locked runtime behaviors:

```text
- explicit worker lifecycle contract documented
- prompt handoff contract documented and enforced by runtime
- host/container path mapping contract documented
- artifact schemas for worker-result.json and agent_result.yaml documented
- deterministic replay command added
- prompt handoff regressions covered by tests
- worktree path and gitdir rewrite regressions covered by tests
- cleanup invariant regressions covered by tests
- lifecycle ordering regressions covered by tests
```

Runtime bugs converted into contract protections:

```text
- missing prompt file now raises a deterministic prompt handoff error before subprocess launch
- replay script now anchors git commands to repo_root instead of ambient cwd
- regression tests protect container-visible worktree gitdir rewriting
```

## Acceptance Gate

```text
[x] runtime contracts documented
[x] regression tests added
[x] replay pipeline implemented
[x] real Docker validation passes
[x] cleanup invariants pass
[x] full unittest suite passes
[x] repository clean after execution
[x] all evidence committed
```

## Residual Limits

This phase still proves only the hardened single-worker runtime slice.

It does not prove:

```text
- multi-worker orchestration
- concurrent worker safety
- scheduler correctness
- production-scale reliability
- complex task quality beyond the minimal OK-path validation
```
