# Real Worker Validation Baseline

## Purpose

This document freezes the known-good single-worker Docker runtime validation slice before further contract hardening.

It captures:

- the validated branch lineage
- the proof commit references
- the exact replay command shape
- the known-good artifact examples
- the runtime assumptions that were true when the validation passed

## Baseline References

Validated branch lineage:

```text
feature/real-codex-worker-validation
```

Proof report commit:

```text
45349f9ee52493e5c4955785af5a7e511acd9b60
docs(runtime): add real codex worker validation report
```

Known-good runtime implementation commit referenced by the original report payload:

```text
83c1a379fb18058b9e85d6bbbf7b0d88e16c5c45
fix(runtime): resolve worker head from branch ref
```

Runtime evidence report:

```text
reports/runtime/real_codex_worker_validation.md
```

## Exact Replay Commands

Full unit suite:

```bash
PYTHONPATH=src python3 -m unittest discover -s tests -v
```

Real Docker worker validation:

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

Cleanup spot checks used by the baseline report:

```bash
docker ps --format '{{.Names}} {{.Status}} {{.Image}}'
git worktree list
find /mnt/c/users/yuyix/desktop/.agent-worktrees -name '*.tmp'
git status --short --untracked-files=all
```

## Frozen Runtime Assumptions

The validated slice depended on all of the following being true:

```text
- Docker image: agent-swarm-codex-runtime:local
- child worker launched only through Docker
- Docker preflight passed before launch
- writable isolated CODEX_HOME scratch directory created from ~/.codex/auth.json and ~/.codex/config.toml
- worker worktree created outside the repo root under ../.agent-worktrees
- worker .git pointer rewritten for container-visible path resolution before launch
- worker .git pointer restored before host cleanup
- prompt materialized at runtime under /runtime/prompt.txt
- /runtime mounted writable into the container
- child Codex executed with --ephemeral and --add-dir /runtime
- success artifact emitted at /runtime/agent_result.yaml
- host cleanup removed the prompt file, auth scratch dir, worker worktree, and worker branch
```

## Known-Good Output Examples

Successful `worker-result.json` summary:

```json
{
  "ok": true,
  "failure_code": null,
  "failure_reason": null,
  "codex_exit_code": 0,
  "container_exit_code": 0
}
```

Known-good `agent_result.yaml` snapshot:

```yaml
status: success
worker_id: W01
task_id: hello_validation
commit_sha: 83c1a379fb18058b9e85d6bbbf7b0d88e16c5c45
summary: codex worker executed successfully
artifacts:
  - agent_result.yaml
```

Known-good lifecycle markers:

```text
agent_started
agent_exited
prompt_cleaned
worktree_removed
auth_home_removed
```

## Baseline Limits

This baseline proves only the single validated runtime slice:

```text
Supervisor -> Docker Runtime -> Codex Exec -> Artifact -> Exit -> Cleanup
```

It does not prove:

```text
- multi-worker correctness
- concurrent worker safety
- scheduler behavior
- long-duration runtime stability
- complex task execution quality
```
