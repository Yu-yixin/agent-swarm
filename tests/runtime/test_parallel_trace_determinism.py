from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest

from swarm_orchestrator.runtime import (
    AcceptanceCheck,
    DeclaredPath,
    ParallelResourceLimits,
    ParallelSubtaskExecutionRequest,
    ParallelSubtaskExecutionRunner,
    SubtaskAdapterRequest,
    SubtaskAdapterResult,
    TaskSplitPlan,
    TaskSplitSubtask,
)
from swarm_orchestrator.worktree import WorktreeManager

from tests.runtime_test_support import init_repo


@dataclass(frozen=True, slots=True)
class AdapterScenario:
    sleep_seconds: float = 0.0
    artifact_write_order: tuple[str, ...] | None = None


class ScenarioParallelAdapter:
    def __init__(self, *, scenarios: dict[str, AdapterScenario] | None = None) -> None:
        self._scenarios = scenarios or {}

    def execute(self, request: SubtaskAdapterRequest) -> SubtaskAdapterResult:
        scenario = self._scenarios.get(request.subtask.subtask_id, AdapterScenario())
        if scenario.sleep_seconds > 0:
            time.sleep(scenario.sleep_seconds)

        artifacts_by_path = {
            artifact.normalized: artifact for artifact in request.subtask.expected_artifacts
        }
        artifact_order = scenario.artifact_write_order or tuple(artifacts_by_path)
        for artifact_path in artifact_order:
            artifact = artifacts_by_path[artifact_path]
            destination = request.context.worktree_path / artifact.normalized
            destination.parent.mkdir(parents=True, exist_ok=True)
            destination.write_text(f"{request.subtask.subtask_id}:{artifact.normalized}\n", encoding="utf-8")

        return SubtaskAdapterResult(ok=True)


class DelayedCleanupWorktreeManager(WorktreeManager):
    def __init__(self, *, cleanup_delay_seconds: float) -> None:
        self._cleanup_delay_seconds = cleanup_delay_seconds

    def cleanup_worktree(self, spec, plan) -> bool:  # type: ignore[override]
        if self._cleanup_delay_seconds > 0:
            time.sleep(self._cleanup_delay_seconds)
        return super().cleanup_worktree(spec, plan)


def build_subtask(
    subtask_id: str,
    owned_path: str,
    *,
    expected_artifacts: tuple[str, ...] | None = None,
    dependencies: tuple[str, ...] = (),
) -> TaskSplitSubtask:
    declared_artifacts = tuple(
        DeclaredPath.from_raw(path) for path in (expected_artifacts or (owned_path,))
    )
    return TaskSplitSubtask(
        subtask_id=subtask_id,
        role="worker",
        goal=f"Create artifacts for {subtask_id}",
        owned_paths=(DeclaredPath.from_raw(owned_path),),
        read_paths=(DeclaredPath.from_raw("src/"),),
        dependencies=dependencies,
        expected_artifacts=declared_artifacts,
        acceptance=tuple(
            AcceptanceCheck(text=f"{artifact.render()} exists") for artifact in declared_artifacts
        ),
    )


class ParallelTraceDeterminismTests(unittest.TestCase):
    CLEANUP_DELAY_SECONDS = 0.1
    EXECUTION_TIMEOUT_SECONDS = 0.06

    def test_repeated_parallel_runs_identical(self) -> None:
        plan = TaskSplitPlan(
            schema_version=1,
            task_id="parallel_trace_repeatability",
            subtasks=(
                build_subtask("write_a", "scripts/a.sh"),
                build_subtask("write_b", "scripts/b.sh"),
                build_subtask("write_c", "reports/runtime/c.md", dependencies=("write_a", "write_b")),
            ),
        )

        traces: list[str] = []
        for _ in range(3):
            result = self._run_plan(
                plan,
                adapter=ScenarioParallelAdapter(
                    scenarios={
                        "write_a": AdapterScenario(sleep_seconds=0.01),
                        "write_b": AdapterScenario(sleep_seconds=0.01),
                        "write_c": AdapterScenario(sleep_seconds=0.01),
                    }
                ),
                worktree_manager=DelayedCleanupWorktreeManager(
                    cleanup_delay_seconds=self.CLEANUP_DELAY_SECONDS
                ),
                max_parallel_workers=2,
                per_worker_timeout_seconds=self.EXECUTION_TIMEOUT_SECONDS,
            )
            self.assertEqual(result.status, "ACCEPT")
            traces.append(result.trace_path.read_text(encoding="utf-8"))

        self.assertEqual(traces[0], traces[1])
        self.assertEqual(traces[1], traces[2])

    def test_future_completion_order_does_not_change_trace(self) -> None:
        plan = TaskSplitPlan(
            schema_version=1,
            task_id="parallel_trace_future_order",
            subtasks=(
                build_subtask("write_a", "scripts/a.sh"),
                build_subtask("write_b", "scripts/b.sh"),
                build_subtask("write_c", "reports/runtime/c.md", dependencies=("write_a", "write_b")),
            ),
        )

        slow_a = self._run_plan(
            plan,
            adapter=ScenarioParallelAdapter(
                scenarios={
                    "write_a": AdapterScenario(sleep_seconds=0.04),
                    "write_b": AdapterScenario(sleep_seconds=0.0),
                }
            ),
            max_parallel_workers=2,
        )
        slow_b = self._run_plan(
            plan,
            adapter=ScenarioParallelAdapter(
                scenarios={
                    "write_a": AdapterScenario(sleep_seconds=0.0),
                    "write_b": AdapterScenario(sleep_seconds=0.04),
                }
            ),
            max_parallel_workers=2,
        )

        self.assertEqual(slow_a.status, "ACCEPT")
        self.assertEqual(slow_b.status, "ACCEPT")
        self.assertEqual(
            slow_a.trace_path.read_text(encoding="utf-8"),
            slow_b.trace_path.read_text(encoding="utf-8"),
        )

    def test_filesystem_order_does_not_change_trace(self) -> None:
        plan = TaskSplitPlan(
            schema_version=1,
            task_id="parallel_trace_filesystem_order",
            subtasks=(
                build_subtask(
                    "write_bundle",
                    "reports/runtime/",
                    expected_artifacts=("reports/runtime/z.md", "reports/runtime/a.md"),
                ),
            ),
        )

        first = self._run_plan(
            plan,
            adapter=ScenarioParallelAdapter(
                scenarios={
                    "write_bundle": AdapterScenario(
                        artifact_write_order=("reports/runtime/a.md", "reports/runtime/z.md")
                    )
                }
            ),
        )
        second = self._run_plan(
            plan,
            adapter=ScenarioParallelAdapter(
                scenarios={
                    "write_bundle": AdapterScenario(
                        artifact_write_order=("reports/runtime/z.md", "reports/runtime/a.md")
                    )
                }
            ),
        )

        self.assertEqual(first.status, "ACCEPT")
        self.assertEqual(second.status, "ACCEPT")
        self.assertEqual(
            first.trace_path.read_text(encoding="utf-8"),
            second.trace_path.read_text(encoding="utf-8"),
        )
        self.assertEqual(
            first.results_path.read_text(encoding="utf-8"),
            second.results_path.read_text(encoding="utf-8"),
        )

    def test_concurrent_cleanup_does_not_change_trace(self) -> None:
        plan = TaskSplitPlan(
            schema_version=1,
            task_id="parallel_trace_cleanup",
            subtasks=(
                build_subtask("write_a", "scripts/a.sh"),
                build_subtask("write_b", "scripts/b.sh"),
                build_subtask("write_c", "scripts/c.sh"),
            ),
        )

        first = self._run_plan(
            plan,
            adapter=ScenarioParallelAdapter(
                scenarios={
                    "write_a": AdapterScenario(sleep_seconds=0.01),
                    "write_b": AdapterScenario(sleep_seconds=0.01),
                    "write_c": AdapterScenario(sleep_seconds=0.01),
                }
            ),
            worktree_manager=DelayedCleanupWorktreeManager(
                cleanup_delay_seconds=self.CLEANUP_DELAY_SECONDS
            ),
            max_parallel_workers=3,
            per_worker_timeout_seconds=self.EXECUTION_TIMEOUT_SECONDS,
        )
        second = self._run_plan(
            plan,
            adapter=ScenarioParallelAdapter(
                scenarios={
                    "write_a": AdapterScenario(sleep_seconds=0.01),
                    "write_b": AdapterScenario(sleep_seconds=0.01),
                    "write_c": AdapterScenario(sleep_seconds=0.01),
                }
            ),
            worktree_manager=DelayedCleanupWorktreeManager(
                cleanup_delay_seconds=self.CLEANUP_DELAY_SECONDS
            ),
            max_parallel_workers=3,
            per_worker_timeout_seconds=self.EXECUTION_TIMEOUT_SECONDS,
        )

        self.assertEqual(first.status, "ACCEPT")
        self.assertEqual(second.status, "ACCEPT")
        self.assertEqual(
            first.trace_path.read_text(encoding="utf-8"),
            second.trace_path.read_text(encoding="utf-8"),
        )

    def test_high_load_parallel_validation_still_deterministic(self) -> None:
        plan = TaskSplitPlan(
            schema_version=1,
            task_id="parallel_trace_high_load",
            subtasks=(
                build_subtask("write_a", "scripts/a.sh"),
                build_subtask("write_b", "scripts/b.sh"),
                build_subtask("write_c", "reports/runtime/c.md", dependencies=("write_a",)),
            ),
        )

        first = self._run_under_background_load(
            plan,
            adapter=ScenarioParallelAdapter(
                scenarios={
                    "write_a": AdapterScenario(sleep_seconds=0.005),
                    "write_b": AdapterScenario(sleep_seconds=0.005),
                }
            ),
        )
        second = self._run_under_background_load(
            plan,
            adapter=ScenarioParallelAdapter(
                scenarios={
                    "write_a": AdapterScenario(sleep_seconds=0.005),
                    "write_b": AdapterScenario(sleep_seconds=0.005),
                }
            ),
        )

        self.assertEqual(first.status, "ACCEPT")
        self.assertEqual(second.status, "ACCEPT")
        self.assertEqual(
            first.trace_path.read_text(encoding="utf-8"),
            second.trace_path.read_text(encoding="utf-8"),
        )

    def _run_under_background_load(
        self,
        plan: TaskSplitPlan,
        *,
        adapter: ScenarioParallelAdapter,
    ):
        load_processes = [
            subprocess.Popen(
                [
                    sys.executable,
                    "-c",
                    (
                        "import time\n"
                        "deadline = time.monotonic() + 0.5\n"
                        "value = 0\n"
                        "while time.monotonic() < deadline:\n"
                        "    value += 1\n"
                    ),
                ]
            )
            for _ in range(2)
        ]
        try:
            return self._run_plan(
                plan,
                adapter=adapter,
                worktree_manager=DelayedCleanupWorktreeManager(
                    cleanup_delay_seconds=self.CLEANUP_DELAY_SECONDS
                ),
                max_parallel_workers=2,
                per_worker_timeout_seconds=self.EXECUTION_TIMEOUT_SECONDS,
            )
        finally:
            for process in load_processes:
                process.wait(timeout=5)

    def _run_plan(
        self,
        plan: TaskSplitPlan,
        *,
        adapter: ScenarioParallelAdapter,
        worktree_manager: WorktreeManager | None = None,
        max_parallel_workers: int = 2,
        per_worker_timeout_seconds: float = 5.0,
    ):
        temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(temp_dir.cleanup)
        root = Path(temp_dir.name)
        repo_path = root / "repo"
        init_repo(repo_path)

        runner = ParallelSubtaskExecutionRunner(
            adapter=adapter,
            worktree_manager=worktree_manager,
        )
        return runner.run(
            ParallelSubtaskExecutionRequest(
                repo_path=repo_path,
                base_branch="main",
                plan=plan,
                run_id="parallel-trace-determinism-test",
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


if __name__ == "__main__":
    unittest.main()
