#!/usr/bin/env bash
set -euo pipefail

repo_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$repo_root"

current_branch="$(git branch --show-current)"
run_id="dependency_dag_validation"
output_root="$repo_root/.swarm-runs/dependency-dag-validation"
artifact_root="$repo_root/.artifacts/$run_id"
final_gate_path="$artifact_root/supervisor/final_gate.yaml"
trace_path="$artifact_root/supervisor/dag_execution_trace.yaml"
digest_path="$artifact_root/reactor/supervisor_digest.yaml"
dependency_input_path="$artifact_root/dependency_inputs/W02/W01/base_summary.yaml"

echo "repo_root=$repo_root"
echo "branch=$current_branch"
echo "run_id=$run_id"

status_before="$(git -C "$repo_root" status --short --untracked-files=all)"
if [[ -n "$status_before" ]]; then
  echo "git status must be clean before replay" >&2
  printf '%s\n' "$status_before" >&2
  exit 1
fi

rm -rf "$output_root" "$artifact_root"

echo "== unit tests =="
PYTHONPATH=src python3 -m unittest discover -s tests -v

echo "== dependency dag replay =="
supervisor_result_path="$(
  PYTHONPATH=src python3 - <<'PY'
from pathlib import Path
import subprocess
import sys

from swarm_orchestrator.runtime import ArtifactDependency, MultiWorkerSupervisorRequest, MultiWorkerSupervisorRunner, SupervisorWorkerSpec

repo = Path.cwd().resolve()
base_branch = subprocess.run(
    ["git", "branch", "--show-current"],
    check=True,
    capture_output=True,
    text=True,
).stdout.strip()

workers = [
    SupervisorWorkerSpec(
        worker_id="W01",
        task_id="produce_base",
        branch="worker/W01-produce-base",
        prompt=(
            "Use the absolute path /runtime/base_summary.yaml, starting with a slash.\n"
            "Do not create a relative runtime/ directory in the worktree.\n"
            "Run exactly this shell command:\n"
            "cat >/runtime/base_summary.yaml <<'EOF'\n"
            "base_summary:\n"
            "  source: W01\n"
            "  status: ready\n"
            "EOF\n"
            "Do not read /dependency-inputs. Keep the worktree clean."
        ),
        produces=("base_summary.yaml",),
    ),
    SupervisorWorkerSpec(
        worker_id="W02",
        task_id="consume_base_a",
        branch="worker/W02-consume-base-a",
        prompt=(
            "Use absolute paths only.\n"
            "Read /dependency-inputs/W01/base_summary.yaml.\n"
            "Verify /dependency-inputs/W03/analysis_b.yaml does not exist. If it exists, fail.\n"
            "Do not create a relative runtime/ directory in the worktree.\n"
            "Run exactly this shell command:\n"
            "cat >/runtime/analysis_a.yaml <<'EOF'\n"
            "analysis_a:\n"
            "  source: W02\n"
            "  upstream: W01\n"
            "EOF\n"
            "Keep the worktree clean."
        ),
        depends_on=("W01",),
        consumes=(ArtifactDependency(worker_id="W01", artifact="base_summary.yaml"),),
        produces=("analysis_a.yaml",),
    ),
    SupervisorWorkerSpec(
        worker_id="W03",
        task_id="consume_base_b",
        branch="worker/W03-consume-base-b",
        prompt=(
            "Use absolute paths only.\n"
            "Read /dependency-inputs/W01/base_summary.yaml.\n"
            "Verify /dependency-inputs/W02/analysis_a.yaml does not exist. If it exists, fail.\n"
            "Do not create a relative runtime/ directory in the worktree.\n"
            "Run exactly this shell command:\n"
            "cat >/runtime/analysis_b.yaml <<'EOF'\n"
            "analysis_b:\n"
            "  source: W03\n"
            "  upstream: W01\n"
            "EOF\n"
            "Keep the worktree clean."
        ),
        depends_on=("W01",),
        consumes=(ArtifactDependency(worker_id="W01", artifact="base_summary.yaml"),),
        produces=("analysis_b.yaml",),
    ),
    SupervisorWorkerSpec(
        worker_id="W04",
        task_id="aggregate_results",
        branch="worker/W04-aggregate-results",
        prompt=(
            "Use absolute paths only.\n"
            "Read /dependency-inputs/W02/analysis_a.yaml and /dependency-inputs/W03/analysis_b.yaml.\n"
            "Verify /dependency-inputs/W01/base_summary.yaml does not exist. If it exists, fail.\n"
            "Do not create a relative runtime/ directory in the worktree.\n"
            "Run exactly this shell command:\n"
            "cat >/runtime/final_summary.yaml <<'EOF'\n"
            "final_summary:\n"
            "  source: W04\n"
            "  upstream:\n"
            "    - W02\n"
            "    - W03\n"
            "EOF\n"
            "Keep the worktree clean."
        ),
        depends_on=("W02", "W03"),
        consumes=(
            ArtifactDependency(worker_id="W02", artifact="analysis_a.yaml"),
            ArtifactDependency(worker_id="W03", artifact="analysis_b.yaml"),
        ),
        produces=("final_summary.yaml",),
    ),
]

request = MultiWorkerSupervisorRequest(
    repo_path=repo,
    base_branch=base_branch,
    docker_image="agent-swarm-codex-runtime:local",
    output_root=repo / ".swarm-runs" / "dependency-dag-validation",
    final_gate_path=repo / ".artifacts" / "dependency_dag_validation" / "supervisor" / "final_gate.yaml",
    run_id="dependency_dag_validation",
    workers=workers,
    timeout_seconds=180,
)

result = MultiWorkerSupervisorRunner().run(request)
print(result.supervisor_result_path)
if not result.passed:
    sys.exit(1)
PY
)"

echo "supervisor_result_json=$supervisor_result_path"
echo "dag_trace_yaml=$trace_path"
echo "reactor_digest_yaml=$digest_path"
echo "final_gate_yaml=$final_gate_path"

echo "== invariant summary =="
PYTHONPATH=src python3 - "$supervisor_result_path" "$dependency_input_path" "$trace_path" "$digest_path" "$final_gate_path" <<'PY'
from pathlib import Path
import json
import sys

from swarm_orchestrator.runtime import parse_yaml_mapping

supervisor_result_path = Path(sys.argv[1])
dependency_input_path = Path(sys.argv[2])
trace_path = Path(sys.argv[3])
digest_path = Path(sys.argv[4])
final_gate_path = Path(sys.argv[5])

payload = json.loads(supervisor_result_path.read_text(encoding="utf-8"))
trace = parse_yaml_mapping(trace_path.read_text(encoding="utf-8"))
digest = parse_yaml_mapping(digest_path.read_text(encoding="utf-8"))
gate = parse_yaml_mapping(final_gate_path.read_text(encoding="utf-8"))

if trace["execution_order"] != ["W01", "W02", "W03", "W04"]:
    raise SystemExit("unexpected DAG execution order")
if trace["execution_layers"] != [["W01"], ["W02", "W03"], ["W04"]]:
    raise SystemExit("unexpected DAG execution layers")
if not dependency_input_path.exists():
    raise SystemExit("declared dependency artifact snapshot missing")
if payload["workers"]["W02"]["dependency_input_dir"] is None:
    raise SystemExit("W02 dependency input directory missing from supervisor result")
if payload["workers"]["W04"]["dependency_input_dir"] is None:
    raise SystemExit("W04 dependency input directory missing from supervisor result")
if digest["dag"]["blocked"] != [] or digest["dag"]["failed"] != []:
    raise SystemExit("reactor digest reported blocked or failed DAG workers")
if gate["passed"] is not True or gate["dag"]["passed"] is not True:
    raise SystemExit("final gate did not pass the DAG run")
if payload["cleanup"]["git_status_clean"] is not True:
    raise SystemExit("cleanup git_status_clean=false")
if payload["cleanup"]["orphan_worktrees"] is not False:
    raise SystemExit("cleanup orphan_worktrees=true")
if payload["cleanup"]["temp_prompt_files"] is not False:
    raise SystemExit("cleanup temp_prompt_files=true")

print(f"passed={str(gate['passed']).lower()}")
print("execution_layers=[[W01],[W02,W03],[W04]]")
print(f"blocked_workers={gate['dag']['blocked_workers']}")
print(f"failed_workers={gate['dag']['failed_workers']}")
PY

echo "== git cleanliness =="
status_after="$(git -C "$repo_root" status --short --untracked-files=all)"
printf '%s\n' "$status_after"
if [[ -n "$status_after" ]]; then
  echo "dependency DAG replay left the repo dirty" >&2
  exit 1
fi
