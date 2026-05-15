from __future__ import annotations

import tempfile
from pathlib import Path
import subprocess
import unittest

from swarm_orchestrator.runtime import (
    ArtifactBus,
    ArtifactBusError,
    MultiWorkerSupervisorRequest,
    MultiWorkerSupervisorRunner,
    RealCodexWorkerValidationRunner,
    RuntimeFailureCode,
    SupervisorWorkerSpec,
)

from tests.runtime_test_support import SimulatedRuntime, init_repo


def build_worker_specs() -> list[SupervisorWorkerSpec]:
    prompt = "Reply with exactly OK and nothing else."
    return [
        SupervisorWorkerSpec(worker_id="W01", task_id="hello_a", branch="worker/W01-hello-a", prompt=prompt),
        SupervisorWorkerSpec(worker_id="W02", task_id="hello_b", branch="worker/W02-hello-b", prompt=prompt),
        SupervisorWorkerSpec(worker_id="W03", task_id="hello_c", branch="worker/W03-hello-c", prompt=prompt),
    ]


class MultiArtifactSimulatedRuntime(SimulatedRuntime):
    def _write_success_artifact(self, launch) -> None:
        super()._write_success_artifact(launch)
        verification_path = launch.worker_root / "verification.yaml"
        metrics_path = launch.worker_root / "metrics.yaml"
        verification_path.write_text("status: success\n", encoding="utf-8")
        metrics_path.write_text("duration_ms: 1\n", encoding="utf-8")


class ArtifactBusTests(unittest.TestCase):
    def test_creates_per_worker_artifact_directories(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            repo_path = root / "repo"
            init_repo(repo_path)

            runner = MultiWorkerSupervisorRunner(
                worker_runner_factory=lambda _spec: RealCodexWorkerValidationRunner(
                    runtime=MultiArtifactSimulatedRuntime()
                )
            )
            result = runner.run(
                MultiWorkerSupervisorRequest(
                    repo_path=repo_path,
                    base_branch="main",
                    docker_image="agent-swarm-codex-runtime:local",
                    output_root=root / "runs",
                    final_gate_path=root / "reports" / "runtime" / "final_gate.yaml",
                    run_id="artifact_bus_validation",
                    workers=build_worker_specs(),
                    required_worker_artifacts=("agent_result.yaml", "verification.yaml", "metrics.yaml"),
                )
            )

            self.assertTrue(result.passed)
            for worker_id in ("W01", "W02", "W03"):
                worker_dir = repo_path / ".artifacts" / "artifact_bus_validation" / "workers" / worker_id
                self.assertTrue((worker_dir / "agent_result.yaml").exists())
                self.assertTrue((worker_dir / "verification.yaml").exists())
                self.assertTrue((worker_dir / "metrics.yaml").exists())

    def test_rejects_duplicate_worker_artifact_target(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            repo_path = root / "repo"
            init_repo(repo_path)

            bus = ArtifactBus(repo_path=repo_path, root=repo_path / ".artifacts" / "run-1")
            worker_root = root / "worker"
            worker_root.mkdir()
            for name in ("agent_result.yaml", "verification.yaml", "metrics.yaml"):
                (worker_root / name).write_text("ok\n", encoding="utf-8")

            bus.collect_worker_artifacts(
                worker_id="W01",
                worker_root=worker_root,
                required_files=("agent_result.yaml", "verification.yaml", "metrics.yaml"),
            )
            with self.assertRaises(ArtifactBusError) as context:
                bus.collect_worker_artifacts(
                    worker_id="W01",
                    worker_root=worker_root,
                    required_files=("agent_result.yaml", "verification.yaml", "metrics.yaml"),
                )

            self.assertEqual(context.exception.code, "ARTIFACT_TARGET_CONFLICT")

    def test_rejects_path_traversal(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            repo_path = root / "repo"
            init_repo(repo_path)

            bus = ArtifactBus(repo_path=repo_path, root=repo_path / ".artifacts" / "run-1")
            worker_root = root / "worker"
            worker_root.mkdir()
            for name in ("agent_result.yaml", "verification.yaml", "metrics.yaml"):
                (worker_root / name).write_text("ok\n", encoding="utf-8")

            with self.assertRaises(ArtifactBusError) as context:
                bus.collect_worker_artifacts(
                    worker_id="../W01",
                    worker_root=worker_root,
                    required_files=("agent_result.yaml", "verification.yaml", "metrics.yaml"),
                )

            self.assertEqual(context.exception.code, "ARTIFACT_PATH_INVALID")

    def test_missing_required_artifact_becomes_artifact_missing(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            repo_path = root / "repo"
            init_repo(repo_path)

            runner = MultiWorkerSupervisorRunner(
                worker_runner_factory=lambda _spec: RealCodexWorkerValidationRunner(
                    runtime=SimulatedRuntime(scenario="missing_artifact")
                )
            )
            result = runner.run(
                MultiWorkerSupervisorRequest(
                    repo_path=repo_path,
                    base_branch="main",
                    docker_image="agent-swarm-codex-runtime:local",
                    output_root=root / "runs",
                    final_gate_path=root / "reports" / "runtime" / "final_gate.yaml",
                    run_id="artifact_bus_validation",
                    workers=build_worker_specs(),
                    required_worker_artifacts=("agent_result.yaml", "verification.yaml", "metrics.yaml"),
                )
            )

            self.assertFalse(result.passed)
            self.assertEqual(result.workers["W01"].failure_code, RuntimeFailureCode.ARTIFACT_MISSING.value)

    def test_artifact_bus_does_not_dirty_git_after_replay(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            repo_path = root / "repo"
            init_repo(repo_path)

            runner = MultiWorkerSupervisorRunner(
                worker_runner_factory=lambda _spec: RealCodexWorkerValidationRunner(
                    runtime=MultiArtifactSimulatedRuntime()
                )
            )
            runner.run(
                MultiWorkerSupervisorRequest(
                    repo_path=repo_path,
                    base_branch="main",
                    docker_image="agent-swarm-codex-runtime:local",
                    output_root=root / "runs",
                    final_gate_path=root / "reports" / "runtime" / "final_gate.yaml",
                    run_id="artifact_bus_validation",
                    workers=build_worker_specs(),
                    required_worker_artifacts=("agent_result.yaml", "verification.yaml", "metrics.yaml"),
                )
            )

            status_output = subprocess.run(
                ["git", "-C", repo_path, "status", "--short", "--untracked-files=all"],
                check=True,
                capture_output=True,
                text=True,
            ).stdout
            self.assertEqual(status_output, "")


if __name__ == "__main__":
    unittest.main()
