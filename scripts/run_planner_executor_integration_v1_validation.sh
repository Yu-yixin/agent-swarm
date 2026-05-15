#!/usr/bin/env bash
set -euo pipefail

repo_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$repo_root"
export PYTHONPATH="$repo_root/src"

summary_dir="$repo_root/.swarm-runs/planner-executor-integration-v1-validation"
summary_path="$summary_dir/summary.json"
report_path="$repo_root/reports/runtime/planner_executor_integration_v1_report.md"
matrix_path="$repo_root/reports/runtime/planner_executor_integration_v1_matrix.yaml"
artifact_root="$repo_root/.artifacts/planner_executor"
fixture_path="$repo_root/tests/fixtures/task_splitting/runtime_task_splitting_demo.yaml"

echo "repo_root=$repo_root"
echo "fixture=$fixture_path"

status_before="$(git -C "$repo_root" status --short --untracked-files=all)"
if [[ -n "$status_before" ]]; then
  echo "git status must be clean before planner executor validation" >&2
  printf '%s\n' "$status_before" >&2
  exit 1
fi

rm -rf "$summary_dir"
rm -rf "$artifact_root"

python3 - "$repo_root" "$fixture_path" "$summary_path" "$report_path" "$matrix_path" "$artifact_root" <<'PY'
from __future__ import annotations

import json
import subprocess
import tempfile
from pathlib import Path
import sys

from swarm_orchestrator.runtime import (
    AcceptanceCheck,
    DeclaredPath,
    PlannerExecutorRequest,
    PlannerExecutorRunner,
    SubtaskAdapterRequest,
    SubtaskAdapterResult,
    SubtaskExecutionRunner,
    TaskSplitPlan,
    TaskSplitSubtask,
    dump_yaml,
    load_task_split_input,
    parse_yaml_mapping,
)
from tests.runtime_test_support import init_repo


repo_root = Path(sys.argv[1])
fixture_path = Path(sys.argv[2])
summary_path = Path(sys.argv[3])
report_path = Path(sys.argv[4])
matrix_path = Path(sys.argv[5])
artifact_root = Path(sys.argv[6])


class ScenarioAdapter:
    def __init__(self, *, scenarios: dict[str, str] | None = None, launch_log: list[str] | None = None) -> None:
        self._scenarios = scenarios or {}
        self._launch_log = launch_log if launch_log is not None else []

    def execute(self, request: SubtaskAdapterRequest) -> SubtaskAdapterResult:
        self._launch_log.append(request.subtask.subtask_id)
        scenario = self._scenarios.get(request.subtask.subtask_id, "success")

        for artifact in request.subtask.expected_artifacts:
            if scenario == "missing_artifact":
                continue
            artifact_path = request.context.worktree_path / artifact.normalized
            artifact_path.parent.mkdir(parents=True, exist_ok=True)
            artifact_path.write_text(f"{request.subtask.subtask_id}\n", encoding="utf-8")

        if scenario == "adapter_failure":
            return SubtaskAdapterResult(ok=False, failure_reason="adapter_failure")
        return SubtaskAdapterResult(ok=True)


def build_subtask(
    subtask_id: str,
    owned_path: str,
    *,
    dependencies: tuple[str, ...] = (),
) -> TaskSplitSubtask:
    owned = DeclaredPath.from_raw(owned_path)
    return TaskSplitSubtask(
        subtask_id=subtask_id,
        role="worker",
        goal=f"Create {owned.render()}",
        owned_paths=(owned,),
        read_paths=(DeclaredPath.from_raw("src/"),),
        dependencies=dependencies,
        expected_artifacts=(owned,),
        acceptance=(AcceptanceCheck(text=f"{owned.render()} exists"),),
    )


def build_invalid_plan() -> TaskSplitPlan:
    return TaskSplitPlan(
        schema_version=1,
        task_id="runtime_task_splitting_demo",
        subtasks=(
            build_subtask("write_one", "scripts/run_demo_validation.sh"),
            build_subtask("write_two", "scripts/run_demo_validation.sh"),
        ),
    )


def execute_accept_path(temp_root: Path):
    repo_path = temp_root / "accept-repo"
    init_repo(repo_path)
    runner = PlannerExecutorRunner(executor=SubtaskExecutionRunner(adapter=ScenarioAdapter()))
    request = PlannerExecutorRequest(
        repo_path=repo_path,
        base_branch="main",
        task_input=load_task_split_input(fixture_path),
        run_id="planner-executor-integration-v1-validation",
        output_root=repo_root / ".swarm-runs",
        artifact_root=artifact_root,
    )
    first = runner.run(request)
    first_trace = first.trace_path.read_text(encoding="utf-8")
    first_final_gate = first.final_gate_path.read_text(encoding="utf-8")
    first_plan = first.split_plan_path.read_text(encoding="utf-8")
    second = runner.run(request)
    return repo_path, first, second, first_trace, first_final_gate, first_plan


def execute_missing_artifact(temp_root: Path):
    repo_path = temp_root / "missing-artifact-repo"
    init_repo(repo_path)
    runner = PlannerExecutorRunner(
        executor=SubtaskExecutionRunner(
            adapter=ScenarioAdapter(scenarios={"write_scripts_run_demo_validation": "missing_artifact"})
        )
    )
    return runner.run(
        PlannerExecutorRequest(
            repo_path=repo_path,
            base_branch="main",
            task_input=load_task_split_input(fixture_path),
            run_id="planner-executor-missing-artifact",
            output_root=temp_root / "runs",
            artifact_root=temp_root / "artifacts-missing",
        )
    )


def execute_invalid_plan(temp_root: Path):
    repo_path = temp_root / "invalid-plan-repo"
    init_repo(repo_path)
    launch_log: list[str] = []
    runner = PlannerExecutorRunner(
        executor=SubtaskExecutionRunner(adapter=ScenarioAdapter(launch_log=launch_log))
    )
    result = runner.run(
        PlannerExecutorRequest(
            repo_path=repo_path,
            base_branch="main",
            task_input=load_task_split_input(fixture_path),
            run_id="planner-executor-invalid-plan",
            output_root=temp_root / "runs-invalid",
            artifact_root=temp_root / "artifacts-invalid",
            plan_override=build_invalid_plan(),
        )
    )
    return result, launch_log


def git_status(path: Path) -> str:
    return subprocess.run(
        ["git", "-C", str(path), "status", "--short", "--untracked-files=all"],
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()


with tempfile.TemporaryDirectory() as temp_dir:
    temp_root = Path(temp_dir)
    accept_repo_path, accept_first, accept_second, first_trace, first_final_gate, first_plan = execute_accept_path(temp_root)
    missing_result = execute_missing_artifact(temp_root)
    invalid_result, invalid_launch_log = execute_invalid_plan(temp_root)

    accept_trace = parse_yaml_mapping(accept_second.trace_path.read_text(encoding="utf-8"))
    accept_gate = parse_yaml_mapping(accept_second.final_gate_path.read_text(encoding="utf-8"))
    missing_gate = parse_yaml_mapping(missing_result.final_gate_path.read_text(encoding="utf-8"))
    invalid_gate = parse_yaml_mapping(invalid_result.final_gate_path.read_text(encoding="utf-8"))

    checks = {
        "high_level_task_to_final_gate_verified": (
            accept_second.status == "ACCEPT"
            and accept_second.high_level_task_path.exists()
            and accept_second.split_plan_path.exists()
            and accept_second.trace_path.exists()
            and accept_second.final_gate_path.exists()
        ),
        "planner_output_contract_matches_executor_input_contract": (
            accept_gate["final_gate"]["planner_output_contract_matches_executor_input_contract"] is True
        ),
        "invalid_split_plan_rejected_before_execution": (
            invalid_result.status == "REJECT"
            and invalid_result.failure_reason == "ownership_violation"
            and invalid_launch_log == []
        ),
        "deterministic_trace_verified": (
            accept_second.trace_path.read_text(encoding="utf-8") == first_trace
        ),
        "idempotency_verified": (
            accept_second.final_gate_path.read_text(encoding="utf-8") == first_final_gate
            and accept_second.split_plan_path.read_text(encoding="utf-8") == first_plan
            and git_status(accept_repo_path) == ""
        ),
        "typed_failure_reasons_present": (
            missing_gate["final_gate"]["failure_reason"] == "missing_artifact"
            and invalid_gate["final_gate"]["failure_reason"] == "ownership_violation"
        ),
    }
    passed = all(checks.values())

summary = {
    "passed": passed,
    "phase": "planner_to_executor_integration_v1",
    "task_id": accept_second.task_id,
    "checks": checks,
    "accept_status": accept_second.status,
    "missing_artifact_status": missing_result.status,
    "invalid_plan_status": invalid_result.status,
    "artifacts": [
        str((artifact_root / "supervisor" / "high_level_task.yaml").relative_to(repo_root)),
        str((artifact_root / "supervisor" / "split_plan.yaml").relative_to(repo_root)),
        str((artifact_root / "supervisor" / "subtask_execution_trace.yaml").relative_to(repo_root)),
        str((artifact_root / "supervisor" / "final_gate.yaml").relative_to(repo_root)),
        str(summary_path.relative_to(repo_root)),
        str(report_path.relative_to(repo_root)),
        str(matrix_path.relative_to(repo_root)),
    ],
}
summary_path.parent.mkdir(parents=True, exist_ok=True)
summary_path.write_text(json.dumps(summary, indent=2, sort_keys=True) + "\n", encoding="utf-8")

report_lines = [
    "# Planner Executor Integration V1 Validation",
    "",
    "## Result",
    "",
    f"- passed: {str(passed).lower()}",
    f"- high_level_task_to_final_gate_verified: {str(checks['high_level_task_to_final_gate_verified']).lower()}",
    (
        "- planner_output_contract_matches_executor_input_contract: "
        f"{str(checks['planner_output_contract_matches_executor_input_contract']).lower()}"
    ),
    (
        "- invalid_split_plan_rejected_before_execution: "
        f"{str(checks['invalid_split_plan_rejected_before_execution']).lower()}"
    ),
    f"- deterministic_trace_verified: {str(checks['deterministic_trace_verified']).lower()}",
    f"- idempotency_verified: {str(checks['idempotency_verified']).lower()}",
    f"- typed_failure_reasons_present: {str(checks['typed_failure_reasons_present']).lower()}",
    "",
    "## Command",
    "",
    "```bash",
    "scripts/run_planner_executor_integration_v1_validation.sh",
    "```",
    "",
    "## Artifacts",
    "",
    f"- {(artifact_root / 'supervisor' / 'high_level_task.yaml').relative_to(repo_root)}",
    f"- {(artifact_root / 'supervisor' / 'split_plan.yaml').relative_to(repo_root)}",
    f"- {(artifact_root / 'supervisor' / 'subtask_execution_trace.yaml').relative_to(repo_root)}",
    f"- {(artifact_root / 'supervisor' / 'final_gate.yaml').relative_to(repo_root)}",
    f"- {summary_path.relative_to(repo_root)}",
    f"- {report_path.relative_to(repo_root)}",
    f"- {matrix_path.relative_to(repo_root)}",
    "",
    "## Final Gate",
    "",
    f"- status: {accept_gate['final_gate']['status']}",
    f"- task_id: {accept_gate['final_gate']['task_id']}",
    (
        "- planner_output_contract_matches_executor_input_contract: "
        f"{str(accept_gate['final_gate']['planner_output_contract_matches_executor_input_contract']).lower()}"
    ),
    f"- entry_count: {len(accept_trace['subtask_execution_trace']['entries'])}",
]
report_path.parent.mkdir(parents=True, exist_ok=True)
report_path.write_text("\n".join(report_lines) + "\n", encoding="utf-8")

matrix_payload = {
    "planner_executor_integration_v1_validation": {
        "passed": passed,
        "task_id": accept_second.task_id,
        "checks": checks,
        "required_artifacts": summary["artifacts"],
        "final_gate_status": accept_gate["final_gate"]["status"],
        "trace_entry_count": len(accept_trace["subtask_execution_trace"]["entries"]),
    }
}
matrix_path.write_text(dump_yaml(matrix_payload), encoding="utf-8")
PY

status_after="$(git -C "$repo_root" status --short --untracked-files=all)"
if [[ -n "$status_after" ]]; then
  echo "git status must be clean after planner executor validation" >&2
  printf '%s\n' "$status_after" >&2
  exit 1
fi

echo "summary_json=$summary_path"
echo "report_md=$report_path"
echo "matrix_yaml=$matrix_path"
