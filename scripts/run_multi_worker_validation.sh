#!/usr/bin/env bash
set -euo pipefail

repo_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$repo_root"

current_branch="$(git branch --show-current)"
output_root="$repo_root/.swarm-runs/multi-worker-validation"
final_gate_path="$repo_root/reports/runtime/final_gate.yaml"
matrix_path="$repo_root/reports/runtime/multi_worker_validation_matrix.yaml"
report_path="$repo_root/reports/runtime/multi_worker_orchestration_v1_report.md"

echo "repo_root=$repo_root"
echo "branch=$current_branch"
echo "output_root=$output_root"

echo "== unit tests =="
PYTHONPATH=src python3 -m unittest discover -s tests -v

echo "== multi-worker validation =="
supervisor_result_path="$(
  PYTHONPATH=src python3 - <<'PY'
from pathlib import Path
import subprocess
import sys

from swarm_orchestrator.runtime import (
    MultiWorkerSupervisorRequest,
    MultiWorkerSupervisorRunner,
    SupervisorWorkerSpec,
)

repo = Path.cwd().resolve()
base_branch = subprocess.run(
    ["git", "branch", "--show-current"],
    check=True,
    capture_output=True,
    text=True,
).stdout.strip()
prompt = "Reply with exactly OK and nothing else."
request = MultiWorkerSupervisorRequest(
    repo_path=repo,
    base_branch=base_branch,
    docker_image="agent-swarm-codex-runtime:local",
    output_root=repo / ".swarm-runs" / "multi-worker-validation",
    final_gate_path=repo / "reports" / "runtime" / "final_gate.yaml",
    run_id="multi_worker_validation",
    workers=[
        SupervisorWorkerSpec(
            worker_id="W01",
            task_id="hello_a",
            branch="worker/W01-hello-a",
            prompt=prompt,
        ),
        SupervisorWorkerSpec(
            worker_id="W02",
            task_id="hello_b",
            branch="worker/W02-hello-b",
            prompt=prompt,
        ),
        SupervisorWorkerSpec(
            worker_id="W03",
            task_id="hello_c",
            branch="worker/W03-hello-c",
            prompt=prompt,
        ),
    ],
    timeout_seconds=180,
)
result = MultiWorkerSupervisorRunner().run(request)
print(result.supervisor_result_path)
if not result.passed:
    sys.exit(1)
PY
)"

echo "supervisor_result_json=$supervisor_result_path"
echo "final_gate_yaml=$final_gate_path"

python3 - <<'PY' "$supervisor_result_path" "$matrix_path" "$report_path" "$repo_root" "$current_branch"
from pathlib import Path
import json
import sys

supervisor_result_path = Path(sys.argv[1])
matrix_path = Path(sys.argv[2])
report_path = Path(sys.argv[3])
repo_root = Path(sys.argv[4])
current_branch = sys.argv[5]

payload = json.loads(supervisor_result_path.read_text(encoding="utf-8"))
workers = payload["workers"]

matrix_lines = [
    "validation_cases:",
    "  - name: three_worker_success",
    "    expected: passed=true",
    f"    observed: passed={'true' if payload['passed'] else 'false'}",
    "  - name: unique_worker_artifacts",
    "    expected: all artifact paths are distinct",
    f"    observed: {'true' if len({workers[w]['artifact_path'] for w in workers}) == len(workers) else 'false'}",
    "  - name: unique_worker_branches",
    "    expected: all worker branches are distinct",
    f"    observed: {'true' if len({workers[w]['worker_branch'] for w in workers}) == len(workers) else 'false'}",
    "  - name: failure_propagation",
    "    expected: any worker failure forces final_gate.passed=false",
    "    observed: covered-by-unittest",
    "  - name: cleanup_invariants",
    "    expected: git clean, no orphan worktrees, no temp prompt files",
    f"    observed: {'true' if payload['cleanup']['git_status_clean'] and not payload['cleanup']['orphan_worktrees'] and not payload['cleanup']['temp_prompt_files'] else 'false'}",
]
matrix_path.write_text("\n".join(matrix_lines) + "\n", encoding="utf-8")

worker_lines = []
for worker_id in ("W01", "W02", "W03"):
    worker = workers[worker_id]
    worker_lines.extend(
        [
            f"- `{worker_id}`: status=`{worker['status']}`, artifact=`{worker['artifact_path']}`",
            f"  validation_report=`{worker['validation_report_path']}`",
        ]
    )

report_lines = [
    "# Multi-worker Orchestration v1 Report",
    "",
    f"- Branch: `{current_branch}`",
    "- Run ID: `multi_worker_validation`",
    "- Runtime: `agent-swarm-codex-runtime:local`",
    "",
    "## Commands",
    "",
    "- `PYTHONPATH=src python3 -m unittest discover -s tests -v`",
    "- `scripts/run_multi_worker_validation.sh`",
    "",
    "## Summary",
    "",
    f"- `passed={str(payload['passed']).lower()}`",
    f"- `worker_count={payload['worker_count']}`",
    f"- `success_count={payload['success_count']}`",
    f"- `failure_count={payload['failure_count']}`",
    "",
    "## Worker Artifacts",
    "",
    *worker_lines,
    "",
    "## Cleanup",
    "",
    f"- `git_status_clean={str(payload['cleanup']['git_status_clean']).lower()}`",
    f"- `orphan_worktrees={str(payload['cleanup']['orphan_worktrees']).lower()}`",
    f"- `temp_prompt_files={str(payload['cleanup']['temp_prompt_files']).lower()}`",
    "",
    "## Evidence Paths",
    "",
    f"- `reports/runtime/final_gate.yaml`",
    f"- `reports/runtime/multi_worker_validation_matrix.yaml`",
    f"- `reports/runtime/multi_worker_orchestration_v1_report.md`",
    f"- `{supervisor_result_path.relative_to(repo_root)}`",
    "",
]
report_path.write_text("\n".join(report_lines), encoding="utf-8")
PY

echo "== invariant summary =="
python3 - <<'PY' "$supervisor_result_path"
from pathlib import Path
import json
import sys

payload = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
print(f"passed={str(payload['passed']).lower()}")
print(f"worker_count={payload['worker_count']}")
print(f"success_count={payload['success_count']}")
print(f"failure_count={payload['failure_count']}")
for worker_id in ("W01", "W02", "W03"):
    worker = payload["workers"][worker_id]
    print(
        f"{worker_id}: status={worker['status']} codex_exit_code={worker['codex_exit_code']} "
        f"container_exit_code={worker['container_exit_code']}"
    )
PY

echo "== cleanup checks =="
docker ps --format '{{.Names}} {{.Status}} {{.Image}}'
git -C "$repo_root" worktree list
if [[ -d "$repo_root/../.agent-worktrees" ]]; then
  find "$repo_root/../.agent-worktrees" -name 'prompt.txt' -o -name '*.tmp'
fi

echo "== git cleanliness =="
status_output="$(git -C "$repo_root" status --short --untracked-files=all)"
printf '%s\n' "$status_output"
if [[ -n "$status_output" ]]; then
  echo "multi-worker replay left the repo dirty" >&2
  exit 1
fi
