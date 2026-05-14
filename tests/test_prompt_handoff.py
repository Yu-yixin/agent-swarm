from __future__ import annotations

import tempfile
from pathlib import Path
import unittest
from unittest.mock import patch

from swarm_orchestrator.runtime import RealCodexWorkerRequest

from tests.runtime_test_support import DummyAuthRuntime, allow_preflight_result, init_repo, read_lifecycle_events


class PromptHandoffTests(unittest.TestCase):
    def test_prepare_materializes_prompt_file_and_launch_reads_runtime_prompt(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            repo_path = root / "repo"
            init_repo(repo_path)

            runtime = DummyAuthRuntime()
            request = RealCodexWorkerRequest(
                repo_path=repo_path,
                base_branch="main",
                docker_image="agent-swarm-codex-runtime:local",
                output_root=root / "runs",
                prompt="Say OK.",
            )
            launch = runtime.prepare(request)

            self.assertTrue(launch.prompt_file_path.exists())
            self.assertEqual(launch.prompt_file_path.read_text(encoding="utf-8"), "Say OK.")
            command_text = " ".join(launch.command)
            self.assertIn("prompt=$(cat /runtime/prompt.txt)", command_text)
            self.assertIn("--add-dir /runtime", command_text)

            runtime.cleanup(launch)

    def test_missing_prompt_fails_deterministically_before_subprocess_launch(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            repo_path = root / "repo"
            init_repo(repo_path)

            runtime = DummyAuthRuntime(preflight=_PassingPreflight())
            request = RealCodexWorkerRequest(
                repo_path=repo_path,
                base_branch="main",
                docker_image="agent-swarm-codex-runtime:local",
                output_root=root / "runs",
                prompt="Say OK.",
            )
            launch = runtime.prepare(request)
            launch.prompt_file_path.unlink()

            with patch("swarm_orchestrator.runtime.real_worker.subprocess.run") as run_mock:
                with self.assertRaisesRegex(RuntimeError, "Prompt handoff file is missing"):
                    runtime.launch(launch)
                run_mock.assert_not_called()

            events = read_lifecycle_events(launch.lifecycle_path)
            self.assertIn("prompt_missing", events)
            runtime.cleanup(launch)

    def test_cleanup_removes_prompt_file(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            repo_path = root / "repo"
            init_repo(repo_path)

            runtime = DummyAuthRuntime()
            request = RealCodexWorkerRequest(
                repo_path=repo_path,
                base_branch="main",
                docker_image="agent-swarm-codex-runtime:local",
                output_root=root / "runs",
                prompt="Say OK.",
            )
            launch = runtime.prepare(request)

            runtime.cleanup(launch)

            self.assertFalse(launch.prompt_file_path.exists())


class _PassingPreflight:
    def verify(self, command: tuple[str, ...]):
        return allow_preflight_result()


if __name__ == "__main__":
    unittest.main()
