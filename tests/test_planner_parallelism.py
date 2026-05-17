from __future__ import annotations

import tempfile
from pathlib import Path
import unittest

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
    parse_yaml_mapping,
)

from tests.runtime_test_support import init_repo


class FakeParallelAdapter:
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

        return SubtaskAdapterResult(ok=scenario != "adapter_failure", failure_reason="worker_runtime_error")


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
        parallel_group=parallel_group,
        expected_artifacts=(owned,),
        acceptance=(AcceptanceCheck(text=f"{owned.render()} exists"),),
    )


class PlannerParallelismTests(unittest.TestCase):
    def test_planner_outputs_parallel_groups(self) -> None:
        plan = TaskSplitPlanner().plan_with_parallel_groups(build_task_input())

        self.assertEqual(plan.schema_version, 2)
        self.assertEqual(
            tuple(subtask.parallel_group for subtask in plan.subtasks),
            ("phase_0", "phase_0", "phase_2"),
        )

    def test_executor_accepts_safe_parallel_groups(self) -> None:
        result, _repo_path = self._run_request()

        layers = parse_yaml_mapping(result.validated_execution_layers_path.read_text(encoding="utf-8"))
        self.assertEqual(result.status, "ACCEPT")
        self.assertIsNotNone(result.execution_result)
        self.assertEqual(result.execution_result.execution_layers, (("write_scripts_a", "write_scripts_b"), ("write_reports_runtime_c",)))
        self.assertEqual(layers["validated_execution_layers"]["layers"], [["write_scripts_a", "write_scripts_b"], ["write_reports_runtime_c"]])

    def test_executor_rejects_dependency_inside_parallel_group(self) -> None:
        plan = TaskSplitPlan(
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

        result, _repo_path = self._run_request(plan_override=plan)

        self.assertEqual(result.status, "REJECT")
        self.assertEqual(result.failure_reason, "validation_failed")
        self.assertIsNone(result.execution_result)

    def test_executor_rejects_ownership_overlap_inside_parallel_group(self) -> None:
        plan = TaskSplitPlan(
            schema_version=2,
            task_id=build_task_input().task.task_id,
            subtasks=(
                build_subtask("write_dir", "scripts/", parallel_group="phase_0"),
                build_subtask("write_file", "scripts/a.sh", parallel_group="phase_0"),
            ),
        )

        result, _repo_path = self._run_request(plan_override=plan)

        self.assertEqual(result.status, "REJECT")
        self.assertEqual(result.failure_reason, "ownership_violation")
        self.assertIsNone(result.execution_result)

    def test_executor_rejects_invalid_group_order(self) -> None:
        plan = TaskSplitPlan(
            schema_version=2,
            task_id=build_task_input().task.task_id,
            subtasks=(
                build_subtask(
                    "write_report",
                    "reports/runtime/c.md",
                    dependencies=("write_script",),
                    parallel_group="phase_1",
                ),
                build_subtask("write_script", "scripts/a.sh", parallel_group="phase_0"),
            ),
        )

        result, _repo_path = self._run_request(plan_override=plan)

        self.assertEqual(result.status, "REJECT")
        self.assertEqual(result.failure_reason, "validation_failed")

    def test_executor_rejects_missing_parallel_metadata_when_required(self) -> None:
        plan = TaskSplitPlan(
            schema_version=2,
            task_id=build_task_input().task.task_id,
            subtasks=(
                build_subtask("write_script", "scripts/a.sh", parallel_group="phase_0"),
                build_subtask("write_report", "reports/runtime/c.md", parallel_group=None),
            ),
        )

        result, _repo_path = self._run_request(plan_override=plan)

        self.assertEqual(result.status, "REJECT")
        self.assertEqual(result.failure_reason, "validation_failed")

    def test_planner_parallelism_trace_is_deterministic(self) -> None:
        first, _repo_path = self._run_request()
        second, _repo_path_two = self._run_request()

        self.assertEqual(
            first.planner_parallel_groups_path.read_text(encoding="utf-8"),
            second.planner_parallel_groups_path.read_text(encoding="utf-8"),
        )
        self.assertEqual(
            first.validated_execution_layers_path.read_text(encoding="utf-8"),
            second.validated_execution_layers_path.read_text(encoding="utf-8"),
        )
        self.assertEqual(
            first.final_gate_path.read_text(encoding="utf-8"),
            second.final_gate_path.read_text(encoding="utf-8"),
        )

    def test_schema_version_2_required_for_parallel_groups(self) -> None:
        plan = TaskSplitPlan(
            schema_version=1,
            task_id=build_task_input().task.task_id,
            subtasks=(
                build_subtask("write_script", "scripts/a.sh", parallel_group="phase_0"),
            ),
        )

        result, _repo_path = self._run_request(plan_override=plan)

        self.assertEqual(result.status, "REJECT")
        self.assertEqual(result.failure_reason, "validation_failed")

    def _run_request(
        self,
        *,
        plan_override: TaskSplitPlan | None = None,
        adapter: FakeParallelAdapter | None = None,
    ):
        temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(temp_dir.cleanup)
        root = Path(temp_dir.name)
        repo_path = root / "repo"
        init_repo(repo_path)

        runner = PlannerParallelismRunner(
            executor=ParallelSubtaskExecutionRunner(adapter=adapter or FakeParallelAdapter()),
        )
        result = runner.run(
            PlannerParallelismRequest(
                repo_path=repo_path,
                base_branch="main",
                task_input=build_task_input(),
                run_id="planner-parallelism-test",
                output_root=root / "runs",
                artifact_root=root / "artifacts",
                resource_limits=ParallelResourceLimits(
                    max_parallel_workers=2,
                    # Parallel execution now includes isolated worktree setup/cleanup per worker.
                    # The validation contract is about safe group acceptance, not a sub-second runtime budget.
                    per_worker_timeout_seconds=5.0,
                    max_log_size_bytes=1024,
                    max_artifact_size_bytes=1024,
                    kill_policy="mark_failed_after_timeout",
                ),
                plan_override=plan_override,
            )
        )
        return result, repo_path


if __name__ == "__main__":
    unittest.main()
