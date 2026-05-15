#!/usr/bin/env bash
set -euo pipefail

repo_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$repo_root"
pythonpath="$repo_root/src"

current_branch="$(git branch --show-current)"
run_id="reactor_artifact_bus_validation"
output_root="$repo_root/.swarm-runs/$run_id"
artifact_root="$repo_root/.artifacts/$run_id"
final_gate_path="$artifact_root/supervisor/final_gate.yaml"
digest_path="$artifact_root/reactor/supervisor_digest.yaml"
matrix_path="$repo_root/reports/runtime/reactor_artifact_bus_validation_matrix.yaml"
report_path="$repo_root/reports/runtime/reactor_artifact_bus_v1_report.md"

echo "repo_root=$repo_root"
echo "branch=$current_branch"
echo "run_id=$run_id"
echo "artifact_root=$artifact_root"

python3 - <<'PY' "$output_root" "$artifact_root"
from pathlib import Path
import shutil
import sys

for raw_path in sys.argv[1:]:
    path = Path(raw_path)
    if path.exists():
        shutil.rmtree(path)
PY

echo "== unit tests =="
PYTHONPATH="$pythonpath" python3 -m unittest discover -s tests -v

echo "== reactor artifact bus validation =="
supervisor_result_path="$(
  PYTHONPATH="$pythonpath" python3 - <<'PY'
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
run_id = "reactor_artifact_bus_validation"
artifact_root = repo / ".artifacts" / run_id
prompt = "Reply with exactly OK and nothing else."
request = MultiWorkerSupervisorRequest(
    repo_path=repo,
    base_branch=base_branch,
    docker_image="agent-swarm-codex-runtime:local",
    output_root=repo / ".swarm-runs" / run_id,
    artifact_root=artifact_root,
    final_gate_path=artifact_root / "supervisor" / "final_gate.yaml",
    run_id=run_id,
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
echo "supervisor_digest_yaml=$digest_path"
echo "final_gate_yaml=$final_gate_path"

PYTHONPATH="$pythonpath" python3 - <<'PY' "$supervisor_result_path" "$digest_path" "$final_gate_path" "$matrix_path" "$report_path" "$repo_root" "$current_branch" "$run_id"
from pathlib import Path
import json
import sys

from swarm_orchestrator.runtime import parse_yaml_mapping

supervisor_result_path = Path(sys.argv[1])
digest_path = Path(sys.argv[2])
final_gate_path = Path(sys.argv[3])
matrix_path = Path(sys.argv[4])
report_path = Path(sys.argv[5])
repo_root = Path(sys.argv[6])
current_branch = sys.argv[7]
run_id = sys.argv[8]

payload = json.loads(supervisor_result_path.read_text(encoding="utf-8"))
digest = parse_yaml_mapping(digest_path.read_text(encoding="utf-8"))
final_gate = parse_yaml_mapping(final_gate_path.read_text(encoding="utf-8"))

matrix_lines = [
    "scenarios:",
    "  success_3_workers:",
    f"    passed: {'true' if final_gate['passed'] else 'false'}",
    "  missing_verification_artifact:",
    "    expected_failure: VERIFICATION_ARTIFACT_MISSING",
    "  invalid_metrics_artifact:",
    "    expected_failure: METRICS_ARTIFACT_INVALID",
    "  missing_reactor_digest:",
    "    expected_failure: REACTOR_DIGEST_MISSING",
    "  invalid_reactor_digest:",
    "    expected_failure: REACTOR_DIGEST_INVALID",
]
matrix_path.write_text("\n".join(matrix_lines) + "\n", encoding="utf-8")

worker_artifact_lines = []
for worker_id in ("W01", "W02", "W03"):
    worker_artifact_lines.extend(
        [
            f"- `.artifacts/{run_id}/workers/{worker_id}/agent_result.yaml`",
            f"- `.artifacts/{run_id}/workers/{worker_id}/verification.yaml`",
            f"- `.artifacts/{run_id}/workers/{worker_id}/metrics.yaml`",
        ]
    )

report_lines = [
    "# Reactor Artifact Bus v1 Report",
    "",
    f"- Branch: `{current_branch}`",
    f"- Run ID: `{run_id}`",
    "- Runtime: `agent-swarm-codex-runtime:local`",
    "",
    "## Commands",
    "",
    "- `PYTHONPATH=src python3 -m unittest discover -s tests -v`",
    "- `scripts/run_reactor_artifact_bus_validation.sh`",
    "",
    "## Summary",
    "",
    f"- `passed={str(final_gate['passed']).lower()}`",
    f"- `worker_count={final_gate['worker_count']}`",
    f"- `success_count={final_gate['success_count']}`",
    f"- `failure_count={final_gate['failure_count']}`",
    f"- `final_gate.source.type={final_gate['source']['type']}`",
    f"- `digest.validation.all_artifacts_present={str(digest['validation']['all_artifacts_present']).lower()}`",
    f"- `digest.validation.all_artifacts_schema_valid={str(digest['validation']['all_artifacts_schema_valid']).lower()}`",
    "",
    "## Artifact Bus",
    "",
    *worker_artifact_lines,
    f"- `.artifacts/{run_id}/reactor/supervisor_digest.yaml`",
    f"- `.artifacts/{run_id}/supervisor/final_gate.yaml`",
    "",
    "## Cleanup",
    "",
    f"- `git_status_clean={str(final_gate['cleanup']['git_status_clean']).lower()}`",
    f"- `orphan_worktrees={str(final_gate['cleanup']['orphan_worktrees']).lower()}`",
    f"- `temp_prompt_files={str(final_gate['cleanup']['temp_prompt_files']).lower()}`",
    "",
    "## Failure Scenario Coverage",
    "",
    "- `VERIFICATION_ARTIFACT_MISSING`: covered by `tests/test_reactor_digest.py`",
    "- `METRICS_ARTIFACT_INVALID`: covered by `tests/test_reactor_digest.py`",
    "- `REACTOR_DIGEST_MISSING`: covered by `tests/test_supervisor_digest_only_gate.py`",
    "- `REACTOR_DIGEST_INVALID`: covered by `tests/test_supervisor_digest_only_gate.py`",
    "",
    "## Evidence Paths",
    "",
    f"- `{Path('.artifacts') / run_id / 'reactor' / 'supervisor_digest.yaml'}`",
    f"- `{Path('.artifacts') / run_id / 'supervisor' / 'final_gate.yaml'}`",
    f"- `{Path('reports/runtime/reactor_artifact_bus_validation_matrix.yaml')}`",
    f"- `{Path('reports/runtime/reactor_artifact_bus_v1_report.md')}`",
    f"- `{supervisor_result_path.relative_to(repo_root)}`",
    "",
]
report_path.write_text("\n".join(report_lines), encoding="utf-8")
PY

echo "== invariant summary =="
PYTHONPATH="$pythonpath" python3 - <<'PY' "$final_gate_path"
from pathlib import Path
import sys

from swarm_orchestrator.runtime import parse_yaml_mapping

payload = parse_yaml_mapping(Path(sys.argv[1]).read_text(encoding="utf-8"))
print(f"passed={str(payload['passed']).lower()}")
print(f"worker_count={payload['worker_count']}")
print(f"success_count={payload['success_count']}")
print(f"failure_count={payload['failure_count']}")
print(f"final_gate.source.type={payload['source']['type']}")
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
  echo "reactor artifact bus replay left the repo dirty" >&2
  exit 1
fi
