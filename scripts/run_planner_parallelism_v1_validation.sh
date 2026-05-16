#!/usr/bin/env bash
set -euo pipefail

repo_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$repo_root"
export PYTHONPATH="$repo_root/src"

summary_dir="$repo_root/.swarm-runs/planner-parallelism-v1-validation"
summary_path="$summary_dir/summary.json"
report_path="$repo_root/reports/runtime/planner_parallelism_v1_report.md"
matrix_path="$repo_root/reports/runtime/planner_parallelism_v1_matrix.yaml"
artifact_root="$repo_root/.artifacts/planner_parallelism"

echo "repo_root=$repo_root"

status_before="$(git -C "$repo_root" status --short --untracked-files=all)"
if [[ -n "$status_before" ]]; then
  echo "git status must be clean before planner parallelism validation" >&2
  printf '%s\n' "$status_before" >&2
  exit 1
fi

rm -rf "$summary_dir"
rm -rf "$artifact_root"

python3 - "$repo_root" "$summary_path" "$report_path" "$matrix_path" "$artifact_root" <<'PY'
from __future__ import annotations

import json
import tempfile
from pathlib import Path
import sys

from swarm_orchestrator.runtime import (
    AcceptanceCheck,
    DeclaredPath,
    ParallelResourceLimits,
    ParallelSubtaskExecutionRunner,
    PlannerParallelismRequest,
    PlannerParallelismRunner,
    SubtaskAdapterRequest,
    SubtaskAdapterResult,
    TaskSplitInput,
    TaskSplitInputTask,
    TaskSplitPlan,
    TaskSplitPlanner,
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
        self.launch_log: list[str] = []

    def execute(self, request: SubtaskAdapterRequest) -> SubtaskAdapterResult:
        self.launch_log.append(request.subtask.subtask_id)
        scenario = self._scenarios.get(request.subtask.subtask_id, "success")

        for artifact in request.subtask.expected_artifacts:
            if scenario == "missing_artifact":
                continue
            artifact_path = request.context.worktree_path / artifact.normalized
            artifact_path.parent.mkdir(parents=True, exist_ok=True)
            artifact_path.write_text(f"{request.subtask.subtask_id}\n", encoding="utf-8")

        if scenario == "adapter_failure":
            return SubtaskAdapterResult(ok=False, failure_reason="worker_runtime_error")
        return SubtaskAdapterResult(ok=True)


def build_task_input() -> TaskSplitInput:
    return TaskSplitInput(
        task=TaskSplitInputTask(
            task_id="planner_parallelism_demo",
            goal="Plan safe parallel groups",
            constraints=("Validation must be deterministic",),
            expected_outputs=(
                DeclaredPath.from_raw("scripts/a.sh"),
                DeclaredPath.from_raw("scripts/b.sh"),
                DeclaredPath.from_raw("reports/runtime/c.md"),
            ),
            allowed_paths=(
                DeclaredPath.from_raw("scripts/"),
                DeclaredPath.from_raw("reports/runtime/"),
                DeclaredPath.from_raw("tests/"),
            ),
        )
    )


def build_subtask(
    subtask_id: str,
    owned_path: str,
    *,
    dependencies: tuple[str, ...] = (),
    parallel_group: str | None,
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
        parallel_group=parallel_group,
    )


def build_invalid_plan() -> TaskSplitPlan:
    return TaskSplitPlan(
        schema_version=2,
        task_id=build_task_input().task.task_id,
        subtasks=(
            build_subtask("write_script", "scripts/a.sh", parallel_group="phase_0"),
            build_subtask(
                "write_report",
                "reports/runtime/c.md",
                dependencies=("write_script",),
                parallel_group="phase_0",
            ),
        ),
    )


limits = ParallelResourceLimits(
    max_parallel_workers=2,
    per_worker_timeout_seconds=1.0,
    max_log_size_bytes=1024,
    max_artifact_size_bytes=1024,
    kill_policy="mark_failed_after_timeout",
)

with tempfile.TemporaryDirectory() as temp_dir:
    temp_root = Path(temp_dir)
    accept_repo = temp_root / "accept-repo"
    init_repo(accept_repo)

    planner = TaskSplitPlanner()
    plan = planner.plan_with_parallel_groups(build_task_input())
    accept_runner = PlannerParallelismRunner(
        executor=ParallelSubtaskExecutionRunner(adapter=ScenarioAdapter()),
    )
    accept_request = PlannerParallelismRequest(
        repo_path=accept_repo,
        base_branch="main",
        task_input=build_task_input(),
        run_id="planner-parallelism-v1-validation",
        output_root=temp_root / "runs",
        artifact_root=artifact_root,
        resource_limits=limits,
    )
    first = accept_runner.run(accept_request)
    first_plan = first.planner_parallel_groups_path.read_text(encoding="utf-8")
    first_layers = first.validated_execution_layers_path.read_text(encoding="utf-8")
    first_trace = first.execution_result.trace_path.read_text(encoding="utf-8")
    second = accept_runner.run(accept_request)

    invalid_repo = temp_root / "invalid-repo"
    init_repo(invalid_repo)
    invalid_adapter = ScenarioAdapter()
    invalid_result = PlannerParallelismRunner(
        executor=ParallelSubtaskExecutionRunner(adapter=invalid_adapter),
    ).run(
        PlannerParallelismRequest(
            repo_path=invalid_repo,
            base_branch="main",
            task_input=build_task_input(),
            run_id="planner-parallelism-invalid",
            output_root=temp_root / "runs-invalid",
            artifact_root=temp_root / "artifacts-invalid",
            resource_limits=limits,
            plan_override=build_invalid_plan(),
        )
    )

    final_gate = parse_yaml_mapping(second.final_gate_path.read_text(encoding="utf-8"))
    safety_report = parse_yaml_mapping(second.parallel_safety_report_path.read_text(encoding="utf-8"))

    checks = {
        "schema_version_2_verified": plan.schema_version == 2,
        "planner_outputs_parallel_groups": all(subtask.parallel_group is not None for subtask in plan.subtasks),
        "executor_validates_parallel_groups": final_gate["final_gate"]["executor_validates_parallel_groups"] is True,
        "unsafe_parallel_groups_rejected_before_execution": (
            invalid_result.status == "REJECT"
            and invalid_result.execution_result is None
            and invalid_adapter.launch_log == []
        ),
        "safe_parallel_groups_executed": second.status == "ACCEPT",
        "deterministic_plan_and_trace_verified": (
            second.planner_parallel_groups_path.read_text(encoding="utf-8") == first_plan
            and second.validated_execution_layers_path.read_text(encoding="utf-8") == first_layers
            and second.execution_result.trace_path.read_text(encoding="utf-8") == first_trace
        ),
        "final_gate_written": second.final_gate_path.exists(),
    }
    passed = all(checks.values())

summary = {
    "passed": passed,
    "phase": "planner_parallelism_v1",
    "task_id": second.task_id,
    "checks": checks,
    "accept_status": second.status,
    "invalid_status": invalid_result.status,
    "artifacts": [
        str((artifact_root / "supervisor" / "planner_parallel_groups.yaml").relative_to(repo_root)),
        str((artifact_root / "supervisor" / "validated_execution_layers.yaml").relative_to(repo_root)),
        str((artifact_root / "supervisor" / "parallel_safety_report.yaml").relative_to(repo_root)),
        str((artifact_root / "supervisor" / "final_gate.yaml").relative_to(repo_root)),
        str(summary_path.relative_to(repo_root)),
        str(report_path.relative_to(repo_root)),
        str(matrix_path.relative_to(repo_root)),
    ],
}
summary_path.parent.mkdir(parents=True, exist_ok=True)
summary_path.write_text(json.dumps(summary, indent=2, sort_keys=True) + "\n", encoding="utf-8")

report_lines = [
    "# Planner Parallelism V1 Validation",
    "",
    "## Result",
    "",
    f"- passed: {str(passed).lower()}",
    f"- schema_version_2_verified: {str(checks['schema_version_2_verified']).lower()}",
    f"- planner_outputs_parallel_groups: {str(checks['planner_outputs_parallel_groups']).lower()}",
    f"- executor_validates_parallel_groups: {str(checks['executor_validates_parallel_groups']).lower()}",
    f"- unsafe_parallel_groups_rejected_before_execution: {str(checks['unsafe_parallel_groups_rejected_before_execution']).lower()}",
    f"- safe_parallel_groups_executed: {str(checks['safe_parallel_groups_executed']).lower()}",
    f"- deterministic_plan_and_trace_verified: {str(checks['deterministic_plan_and_trace_verified']).lower()}",
    f"- final_gate_written: {str(checks['final_gate_written']).lower()}",
    "",
    "## Command",
    "",
    "```bash",
    "scripts/run_planner_parallelism_v1_validation.sh",
    "```",
    "",
    "## Artifacts",
    "",
    f"- {(artifact_root / 'supervisor' / 'planner_parallel_groups.yaml').relative_to(repo_root)}",
    f"- {(artifact_root / 'supervisor' / 'validated_execution_layers.yaml').relative_to(repo_root)}",
    f"- {(artifact_root / 'supervisor' / 'parallel_safety_report.yaml').relative_to(repo_root)}",
    f"- {(artifact_root / 'supervisor' / 'final_gate.yaml').relative_to(repo_root)}",
    f"- {summary_path.relative_to(repo_root)}",
    f"- {report_path.relative_to(repo_root)}",
    f"- {matrix_path.relative_to(repo_root)}",
    "",
    "## Final Gate",
    "",
    f"- status: {final_gate['final_gate']['status']}",
    f"- planner_outputs_parallel_groups: {str(final_gate['final_gate']['planner_outputs_parallel_groups']).lower()}",
    f"- executor_validates_parallel_groups: {str(final_gate['final_gate']['executor_validates_parallel_groups']).lower()}",
    f"- safe_parallel_groups_executed: {str(final_gate['final_gate']['safe_parallel_groups_executed']).lower()}",
    "",
    "## Safety Report",
    "",
    f"- status: {safety_report['parallel_safety_report']['status']}",
    f"- group_count: {len(safety_report['parallel_safety_report']['groups'])}",
]
report_path.parent.mkdir(parents=True, exist_ok=True)
report_path.write_text("\n".join(report_lines) + "\n", encoding="utf-8")

matrix_payload = {
    "planner_parallelism_v1_validation": {
        "passed": passed,
        "task_id": second.task_id,
        "checks": checks,
        "required_artifacts": summary["artifacts"],
        "final_gate_status": final_gate["final_gate"]["status"],
        "validated_execution_layers": parse_yaml_mapping(second.validated_execution_layers_path.read_text(encoding="utf-8"))["validated_execution_layers"]["layers"],
    }
}
matrix_path.write_text(dump_yaml(matrix_payload), encoding="utf-8")
PY

status_after="$(git -C "$repo_root" status --short --untracked-files=all)"
if [[ -n "$status_after" ]]; then
  echo "git status must be clean after planner parallelism validation" >&2
  printf '%s\n' "$status_after" >&2
  exit 1
fi

echo "summary_json=$summary_path"
echo "report_md=$report_path"
echo "matrix_yaml=$matrix_path"
