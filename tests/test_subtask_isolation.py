from __future__ import annotations

import subprocess
import tempfile
from pathlib import Path
import unittest

from swarm_orchestrator.runtime import (
    AcceptanceCheck,
    DeclaredPath,
    SubtaskAdapterRequest,
    SubtaskAdapterResult,
    SubtaskExecutionRequest,
    SubtaskExecutionRunner,
    TaskSplitPlan,
    TaskSplitSubtask,
    parse_yaml_mapping,
)

from tests.runtime_test_support import init_repo


class FakeSubtaskAdapter:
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


class SubtaskIsolationTests(unittest.TestCase):
    def test_subtask_workspace_created(self) -> None:
        result, _repo_path, _root = self._run_plan(self._build_plan())
        trace = parse_yaml_mapping(result.isolation_trace_path.read_text(encoding="utf-8"))

        entry = trace["isolation_trace"]["entries"][0]
        self.assertTrue(entry["preflight"]["isolated_workspace_created"])
        self.assertTrue(entry["workspace_path"].endswith("/worktrees/write_script"))

    def test_subtask_workspace_cleanup(self) -> None:
        result, _repo_path, root = self._run_plan(self._build_plan())

        self.assertTrue(result.workspace_cleanup_verified)
        workspace_path = root / "runs" / "subtask-isolation-test" / "worktrees" / "write_script"
        self.assertFalse(workspace_path.exists())

    def test_artifacts_collected_from_isolated_workspace(self) -> None:
        result, _repo_path, root = self._run_plan(self._build_plan())
        artifact_collection = parse_yaml_mapping(result.artifact_collection_path.read_text(encoding="utf-8"))

        entry = artifact_collection["artifact_collection"]["entries"][0]
        self.assertTrue(result.artifacts_collected_to_supervisor)
        self.assertTrue(entry["collected"])
        self.assertTrue((root / "artifacts" / entry["destination_path"]).exists())
        self.assertIn("/worktrees/write_script/", entry["source_path"])

    def test_ownership_violation_detected_inside_isolated_workspace(self) -> None:
        result, _repo_path, _root = self._run_plan(
            self._build_plan(),
            adapter=FakeSubtaskAdapter(scenarios={"write_script": "ownership_violation"}),
        )
        trace = parse_yaml_mapping(result.isolation_trace_path.read_text(encoding="utf-8"))

        self.assertEqual(result.status, "REJECT")
        self.assertEqual(result.records[0].reason, "ownership_violation")
        self.assertEqual(
            trace["isolation_trace"]["entries"][0]["decision_reason"],
            "ownership_violation_detected_inside_isolated_workspace",
        )

    def test_supervisor_workspace_not_polluted(self) -> None:
        result, repo_path, _root = self._run_plan(self._build_plan())

        self.assertTrue(result.supervisor_workspace_not_polluted)
        self.assertEqual(self._git_status(repo_path), "")

    def test_isolation_trace_is_deterministic(self) -> None:
        plan = self._build_plan()
        first, _repo_path, _root = self._run_plan(plan)
        second, _repo_path_two, _root_two = self._run_plan(plan)

        self.assertEqual(
            first.isolation_trace_path.read_text(encoding="utf-8"),
            second.isolation_trace_path.read_text(encoding="utf-8"),
        )

    def test_isolation_rerun_is_idempotent(self) -> None:
        temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(temp_dir.cleanup)
        root = Path(temp_dir.name)
        repo_path = root / "repo"
        init_repo(repo_path)

        runner = SubtaskExecutionRunner(adapter=FakeSubtaskAdapter())
        request = SubtaskExecutionRequest(
            repo_path=repo_path,
            base_branch="main",
            plan=self._build_plan(),
            run_id="subtask-isolation-rerun",
            output_root=root / "runs",
            artifact_root=root / "artifacts",
        )
        first = runner.run(request)
        first_trace = first.isolation_trace_path.read_text(encoding="utf-8")
        first_collection = first.artifact_collection_path.read_text(encoding="utf-8")

        second = runner.run(request)

        self.assertEqual(second.status, "ACCEPT")
        self.assertEqual(second.isolation_trace_path.read_text(encoding="utf-8"), first_trace)
        self.assertEqual(second.artifact_collection_path.read_text(encoding="utf-8"), first_collection)
        self.assertEqual(self._git_status(repo_path), "")

    def _build_plan(self) -> TaskSplitPlan:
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
                run_id="subtask-isolation-test",
                output_root=root / "runs",
                artifact_root=root / "artifacts",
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
