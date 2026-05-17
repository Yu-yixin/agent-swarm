from __future__ import annotations

import subprocess
import tempfile
import threading
import time
from pathlib import Path
import unittest

from swarm_orchestrator.runtime import (
    AcceptanceCheck,
    DeclaredPath,
    ParallelResourceLimits,
    ParallelSubtaskExecutionError,
    ParallelSubtaskExecutionRequest,
    ParallelSubtaskExecutionRunner,
    SubtaskAdapterRequest,
    SubtaskAdapterResult,
    TaskSplitPlan,
    TaskSplitSubtask,
    parse_yaml_mapping,
)

from tests.runtime_test_support import init_repo


class FakeParallelAdapter:
    def __init__(self, *, scenarios: dict[str, str] | None = None, sleep_seconds: float = 0.0) -> None:
        self._scenarios = scenarios or {}
        self._sleep_seconds = sleep_seconds
        self._lock = threading.Lock()
        self.current_running = 0
        self.max_running = 0
        self.launch_log: list[str] = []

    def execute(self, request: SubtaskAdapterRequest) -> SubtaskAdapterResult:
        scenario = self._scenarios.get(request.subtask.subtask_id, "success")
        with self._lock:
            self.launch_log.append(request.subtask.subtask_id)
            self.current_running += 1
            if self.current_running > self.max_running:
                self.max_running = self.current_running

        try:
            if scenario == "slow":
                time.sleep(self._sleep_seconds)
            elif self._sleep_seconds > 0:
                time.sleep(self._sleep_seconds)

            for artifact in request.subtask.expected_artifacts:
                if scenario == "missing_artifact":
                    continue
                artifact_path = request.context.worktree_path / artifact.normalized
                artifact_path.parent.mkdir(parents=True, exist_ok=True)
                artifact_path.write_text(f"{request.subtask.subtask_id}\n", encoding="utf-8")

            if scenario == "ownership_violation":
                (request.context.worktree_path / "outside.txt").write_text("violation\n", encoding="utf-8")

            if scenario == "adapter_failure":
                return SubtaskAdapterResult(ok=False, failure_reason="worker_runtime_error")
            return SubtaskAdapterResult(ok=True)
        finally:
            with self._lock:
                self.current_running -= 1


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


class ParallelSubtaskExecutionTests(unittest.TestCase):
    def test_parallel_layers_computed_from_dependencies(self) -> None:
        result, _repo_path = self._run_plan(
            TaskSplitPlan(
                schema_version=1,
                task_id="demo_parallel_execution",
                subtasks=(
                    build_subtask("write_a", "scripts/a.sh"),
                    build_subtask("write_b", "scripts/b.sh"),
                    build_subtask("write_c", "reports/runtime/c.md", dependencies=("write_a", "write_b")),
                ),
            )
        )

        self.assertEqual(result.execution_layers, (("write_a", "write_b"), ("write_c",)))

    def test_independent_subtasks_can_run_same_layer(self) -> None:
        adapter = FakeParallelAdapter(sleep_seconds=0.05)
        result, _repo_path = self._run_plan(
            TaskSplitPlan(
                schema_version=1,
                task_id="demo_parallel_execution",
                subtasks=(
                    build_subtask("write_a", "scripts/a.sh"),
                    build_subtask("write_b", "scripts/b.sh"),
                ),
            ),
            adapter=adapter,
            max_parallel_workers=2,
        )

        self.assertEqual(result.status, "ACCEPT")
        self.assertEqual(result.execution_layers, (("write_a", "write_b"),))
        self.assertGreaterEqual(adapter.max_running, 2)

    def test_dependent_subtask_waits_for_parent(self) -> None:
        result, _repo_path = self._run_plan(
            TaskSplitPlan(
                schema_version=1,
                task_id="demo_parallel_execution",
                subtasks=(
                    build_subtask("write_a", "scripts/a.sh"),
                    build_subtask("write_b", "reports/runtime/b.md", dependencies=("write_a",)),
                ),
            )
        )

        trace = parse_yaml_mapping(result.trace_path.read_text(encoding="utf-8"))
        self.assertEqual(result.execution_layers, (("write_a",), ("write_b",)))
        self.assertEqual(trace["parallel_execution_trace"]["entries"][0]["layer_index"], 0)
        self.assertEqual(trace["parallel_execution_trace"]["entries"][1]["layer_index"], 1)

    def test_parallel_execution_rejects_ownership_overlap(self) -> None:
        adapter = FakeParallelAdapter()
        with self.assertRaises(ParallelSubtaskExecutionError) as context:
            self._run_plan(
                TaskSplitPlan(
                    schema_version=1,
                    task_id="demo_parallel_execution",
                    subtasks=(
                        build_subtask("write_dir", "scripts/"),
                        build_subtask("write_file", "scripts/a.sh"),
                    ),
                ),
                adapter=adapter,
            )

        self.assertEqual(context.exception.code, "OWNERSHIP_CONFLICT")
        self.assertEqual(adapter.launch_log, [])

    def test_failed_dependency_skips_downstream_layer(self) -> None:
        adapter = FakeParallelAdapter(scenarios={"write_a": "missing_artifact"})
        result, _repo_path = self._run_plan(
            TaskSplitPlan(
                schema_version=1,
                task_id="demo_parallel_execution",
                subtasks=(
                    build_subtask("write_a", "scripts/a.sh"),
                    build_subtask("write_b", "scripts/b.sh"),
                    build_subtask("write_c", "reports/runtime/c.md", dependencies=("write_a",)),
                ),
            ),
            adapter=adapter,
            max_parallel_workers=2,
        )

        self.assertEqual(result.status, "REJECT")
        self.assertEqual(result.failed_subtasks, ("write_a",))
        self.assertEqual(result.skipped_subtasks, ("write_c",))
        self.assertIn("write_b", result.passed_subtasks)

    def test_parallel_trace_is_deterministic(self) -> None:
        plan = TaskSplitPlan(
            schema_version=1,
            task_id="demo_parallel_execution",
            subtasks=(
                build_subtask("write_a", "scripts/a.sh"),
                build_subtask("write_b", "scripts/b.sh"),
                build_subtask("write_c", "reports/runtime/c.md", dependencies=("write_a",)),
            ),
        )

        first, _repo_path = self._run_plan(plan, max_parallel_workers=2)
        second, _repo_path_two = self._run_plan(plan, max_parallel_workers=2)

        self.assertEqual(
            first.trace_path.read_text(encoding="utf-8"),
            second.trace_path.read_text(encoding="utf-8"),
        )

    def test_parallel_execution_final_gate_rejects_partial_failure(self) -> None:
        result, _repo_path = self._run_plan(
            TaskSplitPlan(
                schema_version=1,
                task_id="demo_parallel_execution",
                subtasks=(
                    build_subtask("write_a", "scripts/a.sh"),
                    build_subtask("write_b", "scripts/b.sh"),
                ),
            ),
            adapter=FakeParallelAdapter(scenarios={"write_b": "missing_artifact"}),
            max_parallel_workers=2,
        )
        final_gate = parse_yaml_mapping(result.final_gate_path.read_text(encoding="utf-8"))

        self.assertEqual(result.status, "REJECT")
        self.assertEqual(final_gate["final_gate"]["status"], "REJECT")
        self.assertEqual(final_gate["final_gate"]["failed_subtasks"], ["write_b"])

    def test_parallel_execution_respects_max_workers(self) -> None:
        adapter = FakeParallelAdapter(sleep_seconds=0.05)
        result, _repo_path = self._run_plan(
            TaskSplitPlan(
                schema_version=1,
                task_id="demo_parallel_execution",
                subtasks=(
                    build_subtask("write_a", "scripts/a.sh"),
                    build_subtask("write_b", "scripts/b.sh"),
                    build_subtask("write_c", "scripts/c.sh"),
                ),
            ),
            adapter=adapter,
            max_parallel_workers=2,
        )

        self.assertEqual(result.status, "ACCEPT")
        self.assertTrue(result.max_workers_respected)
        self.assertLessEqual(adapter.max_running, 2)

    def test_parallel_worker_timeout_enforced(self) -> None:
        result, _repo_path = self._run_plan(
            TaskSplitPlan(
                schema_version=1,
                task_id="demo_parallel_execution",
                subtasks=(build_subtask("write_a", "scripts/a.sh"),),
            ),
            adapter=FakeParallelAdapter(scenarios={"write_a": "slow"}, sleep_seconds=0.05),
            max_parallel_workers=1,
            per_worker_timeout_seconds=0.01,
        )

        self.assertEqual(result.status, "REJECT")
        self.assertEqual(result.failed_subtasks, ("write_a",))
        self.assertEqual(result.records[0].reason, "worker_timeout")

    def _run_plan(
        self,
        plan: TaskSplitPlan,
        *,
        adapter: FakeParallelAdapter | None = None,
        max_parallel_workers: int = 2,
        per_worker_timeout_seconds: float = 5.0,
    ):
        temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(temp_dir.cleanup)
        root = Path(temp_dir.name)
        repo_path = root / "repo"
        init_repo(repo_path)

        runner = ParallelSubtaskExecutionRunner(adapter=adapter or FakeParallelAdapter())
        result = runner.run(
            ParallelSubtaskExecutionRequest(
                repo_path=repo_path,
                base_branch="main",
                plan=plan,
                run_id="parallel-subtask-execution-test",
                output_root=root / "runs",
                artifact_root=root / "artifacts",
                resource_limits=ParallelResourceLimits(
                    max_parallel_workers=max_parallel_workers,
                    per_worker_timeout_seconds=per_worker_timeout_seconds,
                    max_log_size_bytes=1024,
                    max_artifact_size_bytes=1024,
                    kill_policy="mark_failed_after_timeout",
                ),
            )
        )
        return result, repo_path


if __name__ == "__main__":
    unittest.main()
