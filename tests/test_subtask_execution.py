from __future__ import annotations

import tempfile
from pathlib import Path
import unittest

from swarm_orchestrator.runtime import (
    AcceptanceCheck,
    DeclaredPath,
    SubtaskAdapterRequest,
    SubtaskAdapterResult,
    SubtaskExecutionError,
    SubtaskExecutionRequest,
    SubtaskExecutionRunner,
    TaskSplitPlan,
    TaskSplitSubtask,
    parse_yaml_mapping,
)

from tests.runtime_test_support import init_repo


class FakeSubtaskAdapter:
    def __init__(self, *, scenarios: dict[str, str] | None = None, launch_log: list[str] | None = None) -> None:
        self._scenarios = scenarios or {}
        self._launch_log = launch_log if launch_log is not None else []

    def execute(self, request: SubtaskAdapterRequest) -> SubtaskAdapterResult:
        self._launch_log.append(request.subtask.subtask_id)
        scenario = self._scenarios.get(request.subtask.subtask_id, "success")

        if scenario == "adapter_failure":
            return SubtaskAdapterResult(ok=False, failure_reason="adapter_failure")

        if request.dependency_input_path is not None and not any(request.dependency_input_path.rglob("*")):
            return SubtaskAdapterResult(ok=False, failure_reason="missing_dependency_inputs")

        for artifact in request.subtask.expected_artifacts:
            if scenario == "missing_artifact":
                continue
            artifact_path = request.context.worktree_path / artifact.normalized
            artifact_path.parent.mkdir(parents=True, exist_ok=True)
            artifact_path.write_text(f"{request.subtask.subtask_id}\n", encoding="utf-8")

        if scenario == "ownership_violation":
            violation_path = request.context.worktree_path / "outside.txt"
            violation_path.write_text("violation\n", encoding="utf-8")

        return SubtaskAdapterResult(ok=True)


def build_subtask(
    subtask_id: str,
    owned_path: str,
    *,
    dependencies: tuple[str, ...] = (),
    read_paths: tuple[str, ...] = ("src/",),
    expected_artifacts: tuple[str, ...] | None = None,
) -> TaskSplitSubtask:
    owned = DeclaredPath.from_raw(owned_path)
    artifacts = tuple(DeclaredPath.from_raw(item) for item in expected_artifacts) if expected_artifacts else (owned,)
    return TaskSplitSubtask(
        subtask_id=subtask_id,
        role="worker",
        goal=f"Create {owned.render()}",
        owned_paths=(owned,),
        read_paths=tuple(DeclaredPath.from_raw(item) for item in read_paths),
        dependencies=dependencies,
        expected_artifacts=artifacts,
        acceptance=(AcceptanceCheck(text=f"{owned.render()} exists"),),
    )


class SubtaskExecutionTests(unittest.TestCase):
    def test_subtask_execution_orders_dependencies(self) -> None:
        launch_log: list[str] = []
        result, _repo_path = self._run_plan(
            TaskSplitPlan(
                schema_version=1,
                task_id="demo_subtask_execution",
                subtasks=(
                    build_subtask("write_script", "scripts/run_demo_validation.sh"),
                    build_subtask(
                        "write_report",
                        "reports/runtime/demo_report.md",
                        dependencies=("write_script",),
                    ),
                ),
            ),
            adapter=FakeSubtaskAdapter(launch_log=launch_log),
        )

        trace = parse_yaml_mapping(result.trace_path.read_text(encoding="utf-8"))

        self.assertEqual(result.status, "ACCEPT")
        self.assertEqual(result.execution_order, ("write_script", "write_report"))
        self.assertEqual(launch_log, ["write_script", "write_report"])
        self.assertEqual(
            [item["subtask_id"] for item in trace["subtask_execution_trace"]["execution_order"]],
            ["write_script", "write_report"],
        )

    def test_subtask_execution_rejects_missing_dependency(self) -> None:
        with self.assertRaises(SubtaskExecutionError) as context:
            self._run_plan(
                TaskSplitPlan(
                    schema_version=1,
                    task_id="demo_subtask_execution",
                    subtasks=(
                        build_subtask(
                            "write_script",
                            "scripts/run_demo_validation.sh",
                            dependencies=("missing_subtask",),
                        ),
                    ),
                )
            )

        self.assertEqual(context.exception.code, "MISSING_DEPENDENCY")

    def test_subtask_execution_rejects_cycle(self) -> None:
        with self.assertRaises(SubtaskExecutionError) as context:
            self._run_plan(
                TaskSplitPlan(
                    schema_version=1,
                    task_id="demo_subtask_execution",
                    subtasks=(
                        build_subtask(
                            "write_script",
                            "scripts/run_demo_validation.sh",
                            dependencies=("write_report",),
                        ),
                        build_subtask(
                            "write_report",
                            "reports/runtime/demo_report.md",
                            dependencies=("write_script",),
                        ),
                    ),
                )
            )

        self.assertEqual(context.exception.code, "DEPENDENCY_CYCLE_DETECTED")

    def test_subtask_execution_fails_on_missing_expected_artifact(self) -> None:
        result, _repo_path = self._run_plan(
            TaskSplitPlan(
                schema_version=1,
                task_id="demo_subtask_execution",
                subtasks=(build_subtask("write_script", "scripts/run_demo_validation.sh"),),
            ),
            adapter=FakeSubtaskAdapter(scenarios={"write_script": "missing_artifact"}),
        )

        self.assertEqual(result.status, "REJECT")
        self.assertEqual(result.failed_subtasks, ("write_script",))
        self.assertEqual(result.records[0].reason, "missing_expected_artifact")

    def test_subtask_execution_rejects_ownership_violation(self) -> None:
        result, _repo_path = self._run_plan(
            TaskSplitPlan(
                schema_version=1,
                task_id="demo_subtask_execution",
                subtasks=(build_subtask("write_script", "scripts/run_demo_validation.sh"),),
            ),
            adapter=FakeSubtaskAdapter(scenarios={"write_script": "ownership_violation"}),
        )

        self.assertEqual(result.status, "REJECT")
        self.assertEqual(result.failed_subtasks, ("write_script",))
        self.assertEqual(result.records[0].reason, "ownership_violation")
        self.assertEqual(result.records[0].ownership_check.violations, ("outside.txt",))

    def test_subtask_execution_skips_downstream_on_failure(self) -> None:
        launch_log: list[str] = []
        result, _repo_path = self._run_plan(
            TaskSplitPlan(
                schema_version=1,
                task_id="demo_subtask_execution",
                subtasks=(
                    build_subtask("write_script", "scripts/run_demo_validation.sh"),
                    build_subtask(
                        "write_report",
                        "reports/runtime/demo_report.md",
                        dependencies=("write_script",),
                    ),
                    build_subtask("write_matrix", "reports/runtime/demo_matrix.yaml"),
                ),
            ),
            adapter=FakeSubtaskAdapter(
                scenarios={"write_script": "missing_artifact"},
                launch_log=launch_log,
            ),
        )

        self.assertEqual(launch_log, ["write_script"])
        self.assertEqual(result.failed_subtasks, ("write_script",))
        self.assertEqual(result.skipped_subtasks, ("write_matrix", "write_report"))
        self.assertEqual(result.records[1].status, "SKIPPED")
        self.assertEqual(result.records[2].status, "SKIPPED")

    def test_subtask_execution_writes_final_gate(self) -> None:
        result, _repo_path = self._run_plan(
            TaskSplitPlan(
                schema_version=1,
                task_id="demo_subtask_execution",
                subtasks=(build_subtask("write_script", "scripts/run_demo_validation.sh"),),
            ),
        )

        final_gate = parse_yaml_mapping(result.final_gate_path.read_text(encoding="utf-8"))

        self.assertTrue(result.final_gate_path.exists())
        self.assertEqual(final_gate["final_gate"]["status"], "ACCEPT")
        self.assertEqual(final_gate["final_gate"]["passed_subtasks"], ["write_script"])
        self.assertTrue(final_gate["final_gate"]["git_status_clean"])

    def test_subtask_execution_trace_is_deterministic(self) -> None:
        plan = TaskSplitPlan(
            schema_version=1,
            task_id="demo_subtask_execution",
            subtasks=(
                build_subtask("write_script", "scripts/run_demo_validation.sh"),
                build_subtask(
                    "write_report",
                    "reports/runtime/demo_report.md",
                    dependencies=("write_script",),
                ),
            ),
        )

        first, _ = self._run_plan(plan)
        second, _ = self._run_plan(plan)

        self.assertEqual(
            first.trace_path.read_text(encoding="utf-8"),
            second.trace_path.read_text(encoding="utf-8"),
        )

    def _run_plan(
        self,
        plan: TaskSplitPlan,
        *,
        adapter: FakeSubtaskAdapter | None = None,
    ):
        temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(temp_dir.cleanup)
        root = Path(temp_dir.name)
        repo_path = root / "repo"
        init_repo(repo_path)
        runner = SubtaskExecutionRunner(adapter=adapter or FakeSubtaskAdapter())
        result = runner.run(
            SubtaskExecutionRequest(
                repo_path=repo_path,
                base_branch="main",
                plan=plan,
                run_id="subtask-execution-test",
                output_root=root / "runs",
                artifact_root=root / "artifacts",
            )
        )
        return result, repo_path


if __name__ == "__main__":
    unittest.main()
