from __future__ import annotations

import shutil
import subprocess
import tempfile
from pathlib import Path
import unittest

from swarm_orchestrator.runtime import (
    MultiWorkerSupervisorRequest,
    MultiWorkerSupervisorRunner,
    RealCodexWorkerValidationRunner,
    WorkerSupplementalArtifactWriter,
    parse_yaml_mapping,
)

from tests.runtime_test_support import MainBranchAdvanceRuntime, SimulatedRuntime, init_repo
from tests.test_multi_worker_supervisor import build_worker_specs


class InvalidMetricsArtifactWriter(WorkerSupplementalArtifactWriter):
    def write(self, *, request, result, metrics) -> None:
        super().write(request=request, result=result, metrics=metrics)
        if request.worker_id == "W02":
            result.metrics_artifact_path.write_text("duration_ms:\n  total: nope\n", encoding="utf-8")


class FailureRecoverySuiteIsolationTests(unittest.TestCase):
    def test_repeated_recovery_validation_identical(self) -> None:
        traces = []
        for _ in range(3):
            traces.append(self._run_historically_failing_suite(order=("runtime_freeze", "reactor_digest")))
        self.assertEqual(traces[0], traces[1])
        self.assertEqual(traces[1], traces[2])

    def test_recovery_tests_order_independent(self) -> None:
        forward = self._run_historically_failing_suite(order=("runtime_freeze", "reactor_digest"))
        reverse = self._run_historically_failing_suite(order=("reactor_digest", "runtime_freeze"))
        self.assertEqual(forward, reverse)

    def test_git_refs_not_shared_between_tests(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            repo_path = root / "repo"
            first = self._run_runtime_freeze(repo_path=repo_path, output_root=root / "runs-first", report_root=root / "reports-first", run_id="runtime_freeze_first")
            second = self._run_runtime_freeze(repo_path=repo_path, output_root=root / "runs-second", report_root=root / "reports-second", run_id="runtime_freeze_second")

        self.assertTrue(first["passed"])
        self.assertTrue(second["passed"])
        self.assertTrue(first["main_advanced"])
        self.assertTrue(second["main_advanced"])

    def test_metrics_state_not_shared(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            repo_path = root / "repo"
            first = self._run_reactor_digest(repo_path=repo_path, output_root=root / "runs-first", report_root=root / "reports-first", run_id="reactor_digest_first")
            second = self._run_reactor_digest(repo_path=repo_path, output_root=root / "runs-second", report_root=root / "reports-second", run_id="reactor_digest_second")

        self.assertEqual(first, second)
        self.assertEqual(first["workers"]["success"], 2)
        self.assertEqual(first["workers"]["failed"], 1)
        self.assertEqual(first["failures"][0]["code"], "METRICS_ARTIFACT_INVALID")

    def test_temp_worktrees_not_reused(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            repo_path = root / "repo"
            self._run_runtime_freeze(repo_path=repo_path, output_root=root / "runs-freeze", report_root=root / "reports-freeze", run_id="runtime_freeze")
            self._assert_no_worktree_leftovers(repo_path=repo_path)
            self._run_reactor_digest(repo_path=repo_path, output_root=root / "runs-digest", report_root=root / "reports-digest", run_id="reactor_digest")
            self._assert_no_worktree_leftovers(repo_path=repo_path)

    def test_cleanup_barrier_complete(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            repo_path = root / "repo"
            runtime_freeze = self._run_runtime_freeze(repo_path=repo_path, output_root=root / "runs-freeze", report_root=root / "reports-freeze", run_id="runtime_freeze")
            reactor_digest = self._run_reactor_digest(repo_path=repo_path, output_root=root / "runs-digest", report_root=root / "reports-digest", run_id="reactor_digest")

        self.assertTrue(runtime_freeze["cleanup_clean"])
        self.assertTrue(reactor_digest["cleanup_clean"])

    def _run_historically_failing_suite(self, *, order: tuple[str, str]) -> dict[str, object]:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            repo_path = root / "repo"
            results: dict[str, object] = {}
            for item in order:
                if item == "runtime_freeze":
                    results[item] = self._run_runtime_freeze(
                        repo_path=repo_path,
                        output_root=root / f"runs-{item}",
                        report_root=root / f"reports-{item}",
                        run_id=f"{item}-validation",
                    )
                elif item == "reactor_digest":
                    results[item] = self._run_reactor_digest(
                        repo_path=repo_path,
                        output_root=root / f"runs-{item}",
                        report_root=root / f"reports-{item}",
                        run_id=f"{item}-validation",
                    )
                else:
                    raise AssertionError(f"unknown suite item: {item}")
                self._assert_no_worktree_leftovers(repo_path=repo_path)
            return results

    def _run_runtime_freeze(
        self,
        *,
        repo_path: Path,
        output_root: Path,
        report_root: Path,
        run_id: str,
    ) -> dict[str, object]:
        self._reset_repo(repo_path)
        initial_head = self._git_stdout(repo_path, "rev-parse", "main")
        runner = MultiWorkerSupervisorRunner(
            worker_runner_factory=lambda _spec: RealCodexWorkerValidationRunner(runtime=MainBranchAdvanceRuntime())
        )
        result = runner.run(
            MultiWorkerSupervisorRequest(
                repo_path=repo_path,
                base_branch="main",
                docker_image="agent-swarm-codex-runtime:local",
                output_root=output_root,
                final_gate_path=report_root / "runtime" / "final_gate.yaml",
                run_id=run_id,
                workers=build_worker_specs(),
                parallel_execution=False,
            )
        )
        current_main = self._git_stdout(repo_path, "rev-parse", "main")
        return {
            "passed": result.passed,
            "main_advanced": current_main != initial_head,
            "cleanup_clean": result.cleanup.git_status_clean and not result.cleanup.orphan_worktrees and not result.cleanup.temp_prompt_files,
            "worker_states": {worker_id: summary.status for worker_id, summary in result.workers.items()},
        }

    def _run_reactor_digest(
        self,
        *,
        repo_path: Path,
        output_root: Path,
        report_root: Path,
        run_id: str,
    ) -> dict[str, object]:
        self._reset_repo(repo_path)

        def factory(_spec):
            return RealCodexWorkerValidationRunner(
                runtime=SimulatedRuntime(),
                artifact_writer=InvalidMetricsArtifactWriter(),
            )

        result = MultiWorkerSupervisorRunner(worker_runner_factory=factory).run(
            MultiWorkerSupervisorRequest(
                repo_path=repo_path,
                base_branch="main",
                docker_image="agent-swarm-codex-runtime:local",
                output_root=output_root,
                final_gate_path=report_root / "runtime" / "final_gate.yaml",
                run_id=run_id,
                workers=build_worker_specs(),
                parallel_execution=False,
            )
        )
        digest = parse_yaml_mapping(result.reactor_digest_path.read_text(encoding="utf-8"))
        return {
            "workers": dict(digest["workers"]),
            "failures": list(digest["failures"]),
            "cleanup_clean": result.cleanup.git_status_clean and not result.cleanup.orphan_worktrees and not result.cleanup.temp_prompt_files,
        }

    def _reset_repo(self, repo_path: Path) -> None:
        if repo_path.exists():
            shutil.rmtree(repo_path)
        init_repo(repo_path)

    def _assert_no_worktree_leftovers(self, *, repo_path: Path) -> None:
        worktree_root = repo_path.parent / ".agent-worktrees"
        if not worktree_root.exists():
            return
        remaining = [path for path in worktree_root.iterdir()]
        self.assertEqual(remaining, [])

    def _git_stdout(self, repo_path: Path, *parts: str) -> str:
        return subprocess.run(
            ["git", "-C", repo_path, *parts],
            check=True,
            capture_output=True,
            text=True,
        ).stdout.strip()


if __name__ == "__main__":
    unittest.main()
