#!/usr/bin/env bash
set -euo pipefail

repo_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$repo_root"
export PYTHONPATH="$repo_root/src"

current_branch="$(git branch --show-current)"
output_root="$repo_root/.swarm-runs/real-worker-validation"
skip_unit_tests="${SKIP_UNIT_TESTS:-0}"
worker_timeout_seconds="${REAL_WORKER_TIMEOUT_SECONDS:-180}"

echo "repo_root=$repo_root"
echo "branch=$current_branch"
echo "output_root=$output_root"

if [[ "$skip_unit_tests" != "1" ]]; then
  echo "== focused unit tests =="
  python3 -m unittest \
    tests.test_runtime_validation \
    tests.test_runtime_contract \
    tests.test_container_worktree_mapping \
    tests.test_prompt_handoff \
    tests.test_cleanup_invariants \
    tests.test_worker_verification_artifacts \
    tests.test_worker_metrics_artifacts \
    -v
fi

echo "== real worker validation =="
result_path="$(
  python3 - <<'PY' "$worker_timeout_seconds"
from pathlib import Path
import subprocess
import sys

from swarm_orchestrator.runtime import RealCodexWorkerRequest, RealCodexWorkerValidationRunner

worker_timeout_seconds = int(sys.argv[1])
repo = Path.cwd().resolve()
base_branch = subprocess.run(
    ["git", "branch", "--show-current"],
    check=True,
    capture_output=True,
    text=True,
).stdout.strip()
request = RealCodexWorkerRequest(
    repo_path=repo,
    base_branch=base_branch,
    docker_image="agent-swarm-codex-runtime:local",
    output_root=repo / ".swarm-runs" / "real-worker-validation",
    prompt="Reply with exactly OK and nothing else.",
    timeout_seconds=worker_timeout_seconds,
)
result = RealCodexWorkerValidationRunner().run(request)
print(result.validation_report_path)
if not result.ok:
    sys.exit(1)
PY
)"

echo "worker_result_json=$result_path"
artifact_path="$(python3 - <<'PY' "$result_path"
import json
import sys
from pathlib import Path

payload = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
if not payload["ok"]:
    raise SystemExit("real worker validation returned ok=false")
if payload["codex_exit_code"] != 0:
    raise SystemExit(f"unexpected codex_exit_code={payload['codex_exit_code']}")
if payload["container_exit_code"] != 0:
    raise SystemExit(f"unexpected container_exit_code={payload['container_exit_code']}")
cleanup = payload["cleanup"]
if cleanup["docker_ps_output"] != "":
    raise SystemExit("cleanup left docker container output behind")
if cleanup["tmp_files_output"] != "":
    raise SystemExit("cleanup left tmp files behind")
if cleanup["worktree_exists_after_cleanup"]:
    raise SystemExit("cleanup left worker worktree behind")
if cleanup["prompt_file_exists_after_cleanup"]:
    raise SystemExit("cleanup left prompt file behind")
if cleanup["auth_home_exists_after_cleanup"]:
    raise SystemExit("cleanup left auth scratch dir behind")
print(payload["artifact_path"])
PY
)"
echo "agent_result_yaml=$artifact_path"

echo "== invariant summary =="
python3 - <<'PY' "$result_path"
import json
import sys
from pathlib import Path

payload = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
print(f"ok={str(payload['ok']).lower()}")
print(f"codex_exit_code={payload['codex_exit_code']}")
print(f"container_exit_code={payload['container_exit_code']}")
print(f"artifact_path={payload['artifact_path']}")
print(f"worker_result_path={payload['validation_report_path']}")
print(f"worker_head_sha={payload['worker_head_sha']}")
print(f"cleanup_worktree_exists={str(payload['cleanup']['worktree_exists_after_cleanup']).lower()}")
print(f"cleanup_prompt_exists={str(payload['cleanup']['prompt_file_exists_after_cleanup']).lower()}")
print(f"cleanup_auth_home_exists={str(payload['cleanup']['auth_home_exists_after_cleanup']).lower()}")
print(f"cleanup_tmp_files_empty={str(payload['cleanup']['tmp_files_output'] == '').lower()}")
PY

echo "== cleanup checks =="
docker ps --format '{{.Names}} {{.Status}} {{.Image}}'
git -C "$repo_root" worktree list
if [[ -d "$repo_root/../.agent-worktrees" ]]; then
  find "$repo_root/../.agent-worktrees" -name '*.tmp'
fi

echo "== git cleanliness =="
status_output="$(git -C "$repo_root" status --short --untracked-files=all)"
printf '%s\n' "$status_output"
if [[ -n "$status_output" ]]; then
  echo "runtime replay left the repo dirty" >&2
  exit 1
fi
