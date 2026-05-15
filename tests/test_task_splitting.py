from __future__ import annotations

from pathlib import Path
import unittest

from swarm_orchestrator.contracts import AcceptanceCheck, DeclaredPath, TaskSplitInput, TaskSplitPlan, TaskSplitSubtask
from swarm_orchestrator.runtime import TaskSplitPlanner, TaskSplitValidationError, TaskSplitValidator, dump_yaml, load_task_split_input


FIXTURE_PATH = Path(__file__).resolve().parent / "fixtures" / "task_splitting" / "runtime_task_splitting_demo.yaml"


def build_valid_input() -> TaskSplitInput:
    return load_task_split_input(FIXTURE_PATH)


def build_valid_plan() -> TaskSplitPlan:
    return TaskSplitPlanner().plan(build_valid_input())


class TaskSplittingTests(unittest.TestCase):
    def test_task_split_schema_valid(self) -> None:
        task_input = build_valid_input()
        plan = TaskSplitPlanner().plan(task_input)
        validated = TaskSplitValidator().validate(task_input=task_input, plan=plan)

        self.assertEqual(plan.schema_version, 1)
        self.assertEqual(plan.task_id, task_input.task.task_id)
        self.assertEqual(
            validated.topological_order,
            (
                "write_scripts_run_demo_validation",
                "write_tests_test_demo_validation",
                "write_reports_runtime_demo_validation_report",
            ),
        )
        self.assertEqual(plan.as_mapping()["split_plan"]["task_id"], "runtime_task_splitting_demo")

    def test_task_split_deterministic_output(self) -> None:
        task_input = build_valid_input()
        planner = TaskSplitPlanner()

        first = planner.render_yaml(task_input)
        second = planner.render_yaml(task_input)

        self.assertEqual(first, second)
        self.assertEqual(
            first,
            dump_yaml(planner.plan(task_input).as_mapping()),
        )

    def test_task_split_rejects_duplicate_owned_file(self) -> None:
        task_input = build_valid_input()
        duplicate_path = DeclaredPath.from_raw("scripts/run_demo_validation.sh")
        plan = TaskSplitPlan(
            schema_version=1,
            task_id=task_input.task.task_id,
            subtasks=(
                build_subtask("write_one", duplicate_path),
                build_subtask("write_two", duplicate_path),
            ),
        )

        with self.assertRaises(TaskSplitValidationError) as context:
            TaskSplitValidator().validate(task_input=task_input, plan=plan)

        self.assertEqual(context.exception.code, "OWNERSHIP_CONFLICT")

    def test_task_split_rejects_parent_child_ownership_conflict(self) -> None:
        task_input = build_valid_input()
        plan = TaskSplitPlan(
            schema_version=1,
            task_id=task_input.task.task_id,
            subtasks=(
                build_subtask("write_scripts_dir", DeclaredPath.from_raw("scripts/")),
                build_subtask("write_script_file", DeclaredPath.from_raw("scripts/run_demo_validation.sh")),
            ),
        )

        with self.assertRaises(TaskSplitValidationError) as context:
            TaskSplitValidator().validate(task_input=task_input, plan=plan)

        self.assertEqual(context.exception.code, "OWNERSHIP_CONFLICT")

    def test_task_split_rejects_missing_dependency(self) -> None:
        task_input = build_valid_input()
        plan = TaskSplitPlan(
            schema_version=1,
            task_id=task_input.task.task_id,
            subtasks=(
                build_subtask(
                    "write_script",
                    DeclaredPath.from_raw("scripts/run_demo_validation.sh"),
                    dependencies=("missing_subtask",),
                ),
            ),
        )

        with self.assertRaises(TaskSplitValidationError) as context:
            TaskSplitValidator().validate(task_input=task_input, plan=plan)

        self.assertEqual(context.exception.code, "MISSING_DEPENDENCY")

    def test_task_split_rejects_dependency_cycle(self) -> None:
        task_input = build_valid_input()
        plan = TaskSplitPlan(
            schema_version=1,
            task_id=task_input.task.task_id,
            subtasks=(
                build_subtask(
                    "write_script",
                    DeclaredPath.from_raw("scripts/run_demo_validation.sh"),
                    dependencies=("write_report",),
                ),
                build_subtask(
                    "write_report",
                    DeclaredPath.from_raw("reports/runtime/demo_validation_report.md"),
                    dependencies=("write_script",),
                ),
            ),
        )

        with self.assertRaises(TaskSplitValidationError) as context:
            TaskSplitValidator().validate(task_input=task_input, plan=plan)

        self.assertEqual(context.exception.code, "DEPENDENCY_CYCLE_DETECTED")

    def test_task_split_rejects_artifact_outside_owned_paths(self) -> None:
        task_input = build_valid_input()
        owned_path = DeclaredPath.from_raw("scripts/run_demo_validation.sh")
        plan = TaskSplitPlan(
            schema_version=1,
            task_id=task_input.task.task_id,
            subtasks=(
                build_subtask(
                    "write_script",
                    owned_path,
                    expected_artifacts=(DeclaredPath.from_raw("reports/runtime/demo_validation_report.md"),),
                ),
            ),
        )

        with self.assertRaises(TaskSplitValidationError) as context:
            TaskSplitValidator().validate(task_input=task_input, plan=plan)

        self.assertEqual(context.exception.code, "ARTIFACT_OUTSIDE_OWNED_PATHS")

    def test_task_split_rejects_owned_path_outside_allowed_paths(self) -> None:
        task_input = build_valid_input()
        plan = TaskSplitPlan(
            schema_version=1,
            task_id=task_input.task.task_id,
            subtasks=(
                build_subtask("write_docs", DeclaredPath.from_raw("docs/task_split.md")),
            ),
        )

        with self.assertRaises(TaskSplitValidationError) as context:
            TaskSplitValidator().validate(task_input=task_input, plan=plan)

        self.assertEqual(context.exception.code, "OWNED_PATH_OUTSIDE_ALLOWED_PATHS")


def build_subtask(
    subtask_id: str,
    owned_path: DeclaredPath,
    *,
    dependencies: tuple[str, ...] = (),
    expected_artifacts: tuple[DeclaredPath, ...] | None = None,
) -> TaskSplitSubtask:
    artifacts = expected_artifacts if expected_artifacts is not None else (owned_path,)
    return TaskSplitSubtask(
        subtask_id=subtask_id,
        role="worker",
        goal=f"Create {owned_path.render()}",
        owned_paths=(owned_path,),
        read_paths=(),
        dependencies=dependencies,
        expected_artifacts=artifacts,
        acceptance=(AcceptanceCheck(text=f"{owned_path.render()} exists"),),
    )


if __name__ == "__main__":
    unittest.main()
