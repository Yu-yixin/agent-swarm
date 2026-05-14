from __future__ import annotations

import subprocess
import tempfile
from pathlib import Path
import unittest

from swarm_orchestrator.adapters.base import AdapterRegistry, WorkerAdapter
from swarm_orchestrator.models import LaunchArtifacts, OrchestrationSpec, WorkerRuntimeContext, WorkerState, WorkerTask
from swarm_orchestrator.orchestrator import SwarmOrchestrator


def init_repo(path: Path) -> None:
    subprocess.run(["git", "init", "-b", "main", path], check=True, capture_output=True, text=True)
    subprocess.run(["git", "-C", path, "config", "user.name", "Test User"], check=True)
    subprocess.run(["git", "-C", path, "config", "user.email", "test@example.com"], check=True)
    (path / "README.md").write_text("hello\n", encoding="utf-8")
    subprocess.run(["git", "-C", path, "add", "."], check=True)
    subprocess.run(["git", "-C", path, "commit", "-m", "init"], check=True, capture_output=True, text=True)


class FakeWorkerAdapter(WorkerAdapter):
    @property
    def adapter_id(self) -> str:
        return "fake"

    def prepare_launch(self, task: WorkerTask, context: WorkerRuntimeContext) -> LaunchArtifacts:
        context.worker_root.mkdir(parents=True, exist_ok=True)
        task_file = context.worker_root / "task.txt"
        task_file.write_text(task.prompt, encoding="utf-8")
        transcript_file = context.worker_root / "transcript.txt"
        transcript_file.write_text("", encoding="utf-8")
        return LaunchArtifacts(task_file=task_file, transcript_file=transcript_file, command=("fake", task.task_id))

    def launch(
        self,
        task: WorkerTask,
        context: WorkerRuntimeContext,
        artifacts: LaunchArtifacts,
    ) -> LaunchArtifacts:
        artifacts.return_code = 0
        artifacts.stdout = f"completed {task.task_id}"
        return artifacts


class SwarmOrchestratorTests(unittest.TestCase):
    def test_dry_run_completes_and_writes_artifacts(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            repo_path = root / "repo"
            output_root = root / "runs"
            init_repo(repo_path)

            spec = OrchestrationSpec(
                run_id="dry-run",
                repo_path=repo_path,
                base_branch="main",
                workers=(
                    WorkerTask(
                        task_id="worker-a",
                        title="A",
                        prompt="do a",
                        validation_commands=("python -m unittest -h",),
                    ),
                    WorkerTask(
                        task_id="worker-b",
                        title="B",
                        prompt="do b",
                        depends_on=("worker-a",),
                    ),
                ),
                dry_run=True,
                max_parallel_workers=2,
                output_root=output_root,
            )

            orchestrator = SwarmOrchestrator()
            result = orchestrator.run(spec)

            self.assertTrue(result.succeeded)
            self.assertEqual(result.workers["worker-a"].state, WorkerState.COMPLETED)
            self.assertEqual(result.workers["worker-b"].state, WorkerState.COMPLETED)
            self.assertTrue(result.manifest_path.exists())
            self.assertTrue((output_root / "dry-run" / "workers" / "worker-a" / "worker-task.json").exists())

    def test_validation_failure_routes_feedback_and_cancels_dependents(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            repo_path = root / "repo"
            output_root = root / "runs"
            init_repo(repo_path)

            spec = OrchestrationSpec(
                run_id="validation-failure",
                repo_path=repo_path,
                base_branch="main",
                workers=(
                    WorkerTask(
                        task_id="worker-a",
                        title="A",
                        prompt="do a",
                        adapter="fake",
                        validation_commands=("python -c 'import sys; sys.exit(1)'",),
                    ),
                    WorkerTask(
                        task_id="worker-b",
                        title="B",
                        prompt="do b",
                        adapter="fake",
                        depends_on=("worker-a",),
                    ),
                ),
                output_root=output_root,
            )

            registry = AdapterRegistry([FakeWorkerAdapter()])
            orchestrator = SwarmOrchestrator(adapter_registry=registry)
            result = orchestrator.run(spec)

            self.assertFalse(result.succeeded)
            self.assertEqual(result.workers["worker-a"].state, WorkerState.VALIDATION_FAILED)
            self.assertEqual(result.workers["worker-b"].state, WorkerState.CANCELLED)
            feedback_file = output_root / "validation-failure" / "workers" / "worker-a" / "validation-feedback.json"
            self.assertTrue(feedback_file.exists())


if __name__ == "__main__":
    unittest.main()
