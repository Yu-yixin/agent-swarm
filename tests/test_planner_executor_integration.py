from __future__ import annotations

import subprocess
import tempfile
from pathlib import Path
import unittest

from swarm_orchestrator.runtime import (
    AcceptanceCheck,
    DeclaredPath,
    PlannerExecutorRequest,
    PlannerExecutorRunner,
    SubtaskAdapterRequest,
    SubtaskAdapterResult,
    SubtaskExecutionRunner,
    TaskSplitPlan,
    TaskSplitPlanner,
    TaskSplitSubtask,
    load_task_split_input,
    parse_yaml_mapping,
)

from tests.runtime_test_support import init_repo


FIXTURE_PATH = Path(__file__).resolve().parent / "fixtures" / "task_splitting" / "runtime_task_splitting_demo.yaml"


class FakeSubtaskAdapter:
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


class PlannerExecutorIntegrationTests(unittest.TestCase):
    def test_planner_executor_accept_path(self) -> None:
        result, _repo_path, _root = self._run_integration()

        final_gate = parse_yaml_mapping(result.final_gate_path.read_text(encoding="utf-8"))
        trace = parse_yaml_mapping(result.trace_path.read_text(encoding="utf-8"))

        self.assertEqual(result.status, "ACCEPT")
        self.assertTrue(result.high_level_task_path.exists())
        self.assertTrue(result.split_plan_path.exists())
        self.assertTrue(result.trace_path.exists())
        self.assertTrue(result.final_gate_path.exists())
        self.assertEqual(final_gate["final_gate"]["status"], "ACCEPT")
        self.assertEqual(final_gate["final_gate"]["failure_reason"], None)
        self.assertEqual(len(trace["subtask_execution_trace"]["entries"]), 3)

    def test_planner_output_is_executor_input_compatible(self) -> None:
        task_input = load_task_split_input(FIXTURE_PATH)
        plan = TaskSplitPlanner().plan(task_input)

        result, _repo_path, _root = self._run_integration(task_input=task_input, plan_override=plan)
        saved_plan = parse_yaml_mapping(result.split_plan_path.read_text(encoding="utf-8"))

        self.assertEqual(saved_plan, plan.as_mapping())
        self.assertTrue(result.planner_output_contract_matches_executor_input_contract)
        self.assertEqual(result.execution_result.execution_order, tuple(subtask.subtask_id for subtask in plan.subtasks))

    def test_invalid_split_plan_rejected_before_execution(self) -> None:
        launch_log: list[str] = []
        invalid_plan = TaskSplitPlan(
            schema_version=1,
            task_id="runtime_task_splitting_demo",
            subtasks=(
                build_subtask("write_one", "scripts/run_demo_validation.sh"),
                build_subtask("write_two", "scripts/run_demo_validation.sh"),
            ),
        )

        result, _repo_path, _root = self._run_integration(
            adapter=FakeSubtaskAdapter(launch_log=launch_log),
            plan_override=invalid_plan,
        )
        final_gate = parse_yaml_mapping(result.final_gate_path.read_text(encoding="utf-8"))

        self.assertEqual(result.status, "REJECT")
        self.assertEqual(result.execution_result, None)
        self.assertEqual(result.failure_reason, "ownership_violation")
        self.assertEqual(launch_log, [])
        self.assertFalse(final_gate["final_gate"]["planner_output_contract_matches_executor_input_contract"])

    def test_final_gate_rejects_failed_subtask(self) -> None:
        result, _repo_path, _root = self._run_integration(
            adapter=FakeSubtaskAdapter(
                scenarios={"write_scripts_run_demo_validation": "missing_artifact"},
            )
        )
        final_gate = parse_yaml_mapping(result.final_gate_path.read_text(encoding="utf-8"))
        trace = parse_yaml_mapping(result.trace_path.read_text(encoding="utf-8"))

        self.assertEqual(result.status, "REJECT")
        self.assertEqual(final_gate["final_gate"]["status"], "REJECT")
        self.assertEqual(final_gate["final_gate"]["failure_reason"], "missing_artifact")
        self.assertEqual(final_gate["final_gate"]["failed_subtasks"], ["write_scripts_run_demo_validation"])
        self.assertEqual(trace["subtask_execution_trace"]["entries"][0]["failure_reason"], "missing_artifact")

    def test_planner_executor_trace_is_deterministic(self) -> None:
        first, _repo_path, _root = self._run_integration()
        second, _repo_path_two, _root_two = self._run_integration()

        self.assertEqual(
            first.trace_path.read_text(encoding="utf-8"),
            second.trace_path.read_text(encoding="utf-8"),
        )

    def test_planner_executor_rerun_is_idempotent(self) -> None:
        temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(temp_dir.cleanup)
        root = Path(temp_dir.name)
        repo_path = root / "repo"
        init_repo(repo_path)

        runner = PlannerExecutorRunner(executor=SubtaskExecutionRunner(adapter=FakeSubtaskAdapter()))
        request = PlannerExecutorRequest(
            repo_path=repo_path,
            base_branch="main",
            task_input=load_task_split_input(FIXTURE_PATH),
            run_id="planner-executor-idempotent",
            output_root=root / "runs",
            artifact_root=root / "artifacts",
        )

        first = runner.run(request)
        first_trace = first.trace_path.read_text(encoding="utf-8")
        first_final_gate = first.final_gate_path.read_text(encoding="utf-8")
        first_plan = first.split_plan_path.read_text(encoding="utf-8")

        second = runner.run(request)

        self.assertEqual(second.status, "ACCEPT")
        self.assertEqual(second.trace_path.read_text(encoding="utf-8"), first_trace)
        self.assertEqual(second.final_gate_path.read_text(encoding="utf-8"), first_final_gate)
        self.assertEqual(second.split_plan_path.read_text(encoding="utf-8"), first_plan)
        self.assertEqual(self._git_status(repo_path), "")

    def _run_integration(
        self,
        *,
        adapter: FakeSubtaskAdapter | None = None,
        task_input=None,
        plan_override: TaskSplitPlan | None = None,
    ):
        temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(temp_dir.cleanup)
        root = Path(temp_dir.name)
        repo_path = root / "repo"
        init_repo(repo_path)

        runner = PlannerExecutorRunner(
            executor=SubtaskExecutionRunner(adapter=adapter or FakeSubtaskAdapter()),
        )
        result = runner.run(
            PlannerExecutorRequest(
                repo_path=repo_path,
                base_branch="main",
                task_input=task_input or load_task_split_input(FIXTURE_PATH),
                run_id="planner-executor-test",
                output_root=root / "runs",
                artifact_root=root / "artifacts",
                plan_override=plan_override,
            )
        )
        return result, repo_path, root

    def _git_status(self, repo_path: Path) -> str:
        return subprocess.run(
            ["git", "-C", str(repo_path), "status", "--short", "--untracked-files=all"],
            check=True,
            capture_output=True,
            text=True,
        ).stdout.strip()


if __name__ == "__main__":
    unittest.main()
