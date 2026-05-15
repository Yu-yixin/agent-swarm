#!/usr/bin/env bash
set -euo pipefail

repo_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$repo_root"
export PYTHONPATH="$repo_root/src"

summary_dir="$repo_root/.swarm-runs/subtask-isolation-v1-validation"
summary_path="$summary_dir/summary.json"
report_path="$repo_root/reports/runtime/subtask_isolation_v1_report.md"
matrix_path="$repo_root/reports/runtime/subtask_isolation_v1_matrix.yaml"
artifact_root="$repo_root/.artifacts/subtask_isolation"

echo "repo_root=$repo_root"

status_before="$(git -C "$repo_root" status --short --untracked-files=all)"
if [[ -n "$status_before" ]]; then
  echo "git status must be clean before subtask isolation validation" >&2
  printf '%s\n' "$status_before" >&2
  exit 1
fi

rm -rf "$summary_dir"
rm -rf "$artifact_root"

python3 - "$repo_root" "$summary_path" "$report_path" "$matrix_path" "$artifact_root" <<'PY'
from __future__ import annotations

import json
import subprocess
import tempfile
from pathlib import Path
import sys

from swarm_orchestrator.runtime import (
    AcceptanceCheck,
    DeclaredPath,
    SubtaskAdapterRequest,
    SubtaskAdapterResult,
    SubtaskExecutionRequest,
    SubtaskExecutionRunner,
    TaskSplitPlan,
    TaskSplitSubtask,
    dump_yaml,
    parse_yaml_mapping,
)
from tests.runtime_test_support import init_repo


repo_root = Path(sys.argv[1])
summary_path = Path(sys.argv[2])
report_path = Path(sys.argv[3])
matrix_path = Path(sys.argv[4])
artifact_root = Path(sys.argv[5])


class ScenarioAdapter:
    def __init__(self, *, scenarios: dict[str, str] | None = None) -> None:
        self._scenarios = scenarios or {}

    def execute(self, request: SubtaskAdapterRequest) -> SubtaskAdapterResult:
        scenario = self._scenarios.get(request.subtask.subtask_id, "success")

        if request.dependency_input_path is not None and not any(request.dependency_input_path.rglob("*")):
            return SubtaskAdapterResult(ok=False, failure_reason="missing_dependency_inputs")

        for artifact in request.subtask.expected_artifacts:
            if scenario == "missing_artifact":
                continue
            artifact_path = request.context.worktree_path / artifact.normalized
            artifact_path.parent.mkdir(parents=True, exist_ok=True)
            artifact_path.write_text(f"{request.subtask.subtask_id}\n", encoding="utf-8")

        if scenario == "ownership_violation":
            (request.context.worktree_path / "outside.txt").write_text("violation\n", encoding="utf-8")

        return SubtaskAdapterResult(ok=True)


def build_subtask(
    subtask_id: str,
    owned_path: str,
    *,
    dependencies: tuple[str, ...] = (),
    read_paths: tuple[str, ...] = ("src/",),
) -> TaskSplitSubtask:
    owned = DeclaredPath.from_raw(owned_path)
    return TaskSplitSubtask(
        subtask_id=subtask_id,
        role="worker",
        goal=f"Create {owned.render()}",
        owned_paths=(owned,),
        read_paths=tuple(DeclaredPath.from_raw(item) for item in read_paths),
        dependencies=dependencies,
        expected_artifacts=(owned,),
        acceptance=(AcceptanceCheck(text=f"{owned.render()} exists"),),
    )


def build_plan() -> TaskSplitPlan:
    return TaskSplitPlan(
        schema_version=1,
        task_id="demo_subtask_isolation",
        subtasks=(
            build_subtask("write_script", "scripts/run_demo_validation.sh"),
            build_subtask(
                "write_report",
                "reports/runtime/demo_report.md",
                dependencies=("write_script",),
            ),
        ),
    )


def git_status(path: Path) -> str:
    return subprocess.run(
        ["git", "-C", str(path), "status", "--short", "--untracked-files=all"],
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()


with tempfile.TemporaryDirectory() as temp_dir:
    temp_root = Path(temp_dir)
    accept_repo = temp_root / "accept-repo"
    init_repo(accept_repo)

    accept_request = SubtaskExecutionRequest(
        repo_path=accept_repo,
        base_branch="main",
        plan=build_plan(),
        run_id="subtask-isolation-v1-validation",
        output_root=temp_root / "runs",
        artifact_root=artifact_root,
    )
    accept_runner = SubtaskExecutionRunner(adapter=ScenarioAdapter())
    first = accept_runner.run(accept_request)
    first_trace = first.isolation_trace_path.read_text(encoding="utf-8")
    first_collection = first.artifact_collection_path.read_text(encoding="utf-8")
    second = accept_runner.run(accept_request)

    ownership_repo = temp_root / "ownership-repo"
    init_repo(ownership_repo)
    ownership_result = SubtaskExecutionRunner(
        adapter=ScenarioAdapter(scenarios={"write_script": "ownership_violation"})
    ).run(
        SubtaskExecutionRequest(
            repo_path=ownership_repo,
            base_branch="main",
            plan=build_plan(),
            run_id="subtask-isolation-ownership-violation",
            output_root=temp_root / "runs-ownership",
            artifact_root=temp_root / "artifacts-ownership",
        )
    )

    accept_trace = parse_yaml_mapping(second.isolation_trace_path.read_text(encoding="utf-8"))
    accept_collection = parse_yaml_mapping(second.artifact_collection_path.read_text(encoding="utf-8"))
    accept_gate = parse_yaml_mapping(second.final_gate_path.read_text(encoding="utf-8"))
    ownership_trace = parse_yaml_mapping(ownership_result.isolation_trace_path.read_text(encoding="utf-8"))

    checks = {
        "each_subtask_has_isolated_workspace": all(
            entry["preflight"]["isolated_workspace_created"]
            for entry in accept_trace["isolation_trace"]["entries"]
        ),
        "artifacts_collected_back_to_supervisor": (
            second.artifacts_collected_to_supervisor
            and all(entry["collected"] for entry in accept_collection["artifact_collection"]["entries"])
        ),
        "ownership_violation_detected": (
            ownership_result.status == "REJECT"
            and ownership_trace["isolation_trace"]["entries"][0]["failure_reason"] == "ownership_violation"
        ),
        "supervisor_workspace_not_polluted": (
            second.supervisor_workspace_not_polluted
            and second.git_status_clean
            and git_status(accept_repo) == ""
        ),
        "workspace_cleanup_verified": second.workspace_cleanup_verified,
        "idempotency_verified": (
            second.isolation_trace_path.read_text(encoding="utf-8") == first_trace
            and second.artifact_collection_path.read_text(encoding="utf-8") == first_collection
            and git_status(accept_repo) == ""
        ),
    }
    passed = all(checks.values()) and second.status == "ACCEPT"

summary = {
    "passed": passed,
    "phase": "subtask_isolation_v1",
    "task_id": second.task_id,
    "checks": checks,
    "accept_status": second.status,
    "ownership_violation_status": ownership_result.status,
    "artifacts": [
        str((artifact_root / "supervisor" / "isolation_trace.yaml").relative_to(repo_root)),
        str((artifact_root / "supervisor" / "artifact_collection.yaml").relative_to(repo_root)),
        str((artifact_root / "supervisor" / "final_gate.yaml").relative_to(repo_root)),
        str(summary_path.relative_to(repo_root)),
        str(report_path.relative_to(repo_root)),
        str(matrix_path.relative_to(repo_root)),
    ],
}
summary_path.parent.mkdir(parents=True, exist_ok=True)
summary_path.write_text(json.dumps(summary, indent=2, sort_keys=True) + "\n", encoding="utf-8")

report_lines = [
    "# Subtask Isolation V1 Validation",
    "",
    "## Result",
    "",
    f"- passed: {str(passed).lower()}",
    f"- each_subtask_has_isolated_workspace: {str(checks['each_subtask_has_isolated_workspace']).lower()}",
    f"- artifacts_collected_back_to_supervisor: {str(checks['artifacts_collected_back_to_supervisor']).lower()}",
    f"- ownership_violation_detected: {str(checks['ownership_violation_detected']).lower()}",
    f"- supervisor_workspace_not_polluted: {str(checks['supervisor_workspace_not_polluted']).lower()}",
    f"- workspace_cleanup_verified: {str(checks['workspace_cleanup_verified']).lower()}",
    f"- idempotency_verified: {str(checks['idempotency_verified']).lower()}",
    "",
    "## Command",
    "",
    "```bash",
    "scripts/run_subtask_isolation_v1_validation.sh",
    "```",
    "",
    "## Artifacts",
    "",
    f"- {(artifact_root / 'supervisor' / 'isolation_trace.yaml').relative_to(repo_root)}",
    f"- {(artifact_root / 'supervisor' / 'artifact_collection.yaml').relative_to(repo_root)}",
    f"- {(artifact_root / 'supervisor' / 'final_gate.yaml').relative_to(repo_root)}",
    f"- {summary_path.relative_to(repo_root)}",
    f"- {report_path.relative_to(repo_root)}",
    f"- {matrix_path.relative_to(repo_root)}",
    "",
    "## Final Gate",
    "",
    f"- status: {accept_gate['final_gate']['status']}",
    f"- isolated_workspaces_verified: {str(accept_gate['final_gate']['isolated_workspaces_verified']).lower()}",
    (
        "- artifacts_collected_to_supervisor: "
        f"{str(accept_gate['final_gate']['artifacts_collected_to_supervisor']).lower()}"
    ),
    f"- workspace_cleanup_verified: {str(accept_gate['final_gate']['workspace_cleanup_verified']).lower()}",
]
report_path.parent.mkdir(parents=True, exist_ok=True)
report_path.write_text("\n".join(report_lines) + "\n", encoding="utf-8")

matrix_payload = {
    "subtask_isolation_v1_validation": {
        "passed": passed,
        "task_id": second.task_id,
        "checks": checks,
        "required_artifacts": summary["artifacts"],
        "final_gate_status": accept_gate["final_gate"]["status"],
        "isolation_entry_count": len(accept_trace["isolation_trace"]["entries"]),
        "artifact_collection_entry_count": len(accept_collection["artifact_collection"]["entries"]),
    }
}
matrix_path.write_text(dump_yaml(matrix_payload), encoding="utf-8")
PY

status_after="$(git -C "$repo_root" status --short --untracked-files=all)"
if [[ -n "$status_after" ]]; then
  echo "git status must be clean after subtask isolation validation" >&2
  printf '%s\n' "$status_after" >&2
  exit 1
fi

echo "summary_json=$summary_path"
echo "report_md=$report_path"
echo "matrix_yaml=$matrix_path"
