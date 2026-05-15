from __future__ import annotations

import tempfile
from pathlib import Path
import unittest
from unittest.mock import patch

from swarm_orchestrator.adapters.docker_preflight import DockerCodexRuntimePreflight
from swarm_orchestrator.commands import CommandResult
from swarm_orchestrator.runtime import RealCodexWorkerRequest

from tests.runtime_test_support import DummyAuthRuntime, init_repo, read_lifecycle_events


class ContainerWorktreeMappingTests(unittest.TestCase):
    def test_request_derives_expected_host_and_container_paths(self) -> None:
        repo_path = Path("/tmp/projects/agent-swarm")
        request = RealCodexWorkerRequest(
            repo_path=repo_path,
            base_branch="main",
            docker_image="agent-swarm-codex-runtime:local",
            output_root=Path("/tmp/runs"),
            prompt="OK",
            worker_dirname="worker-x",
        )

        self.assertEqual(request.host_worktree_path, Path("/tmp/projects/.agent-worktrees/worker-x"))
        self.assertEqual(request.container_worktree_path, "/desktop/.agent-worktrees/worker-x")

    def test_prepare_rewrites_worktree_git_pointer_for_container_visibility(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            repo_path = root / "repo"
            init_repo(repo_path)

            runtime = _NoRemoveWorktreeRuntime()
            request = RealCodexWorkerRequest(
                repo_path=repo_path,
                base_branch="main",
                docker_image="agent-swarm-codex-runtime:local",
                output_root=root / "runs",
                prompt="OK",
            )
            launch = runtime.prepare(request)

            self.assertEqual(
                launch.worktree_git_file_path.read_text(encoding="utf-8"),
                "gitdir: /workspace/.git/worktrees/demo-worker\n",
            )

            runtime.cleanup(launch)

            self.assertEqual(
                launch.worktree_git_file_path.read_text(encoding="utf-8"),
                launch.original_worktree_git_file,
            )

    def test_launch_command_mounts_workspace_desktop_runtime_and_auth_home(self) -> None:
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
                prompt="OK",
            )
            launch = runtime.prepare(request)

            command_text = " ".join(launch.command)
            self.assertIn(f"-v {repo_path / '.git'}:/workspace/.git:ro", command_text)
            self.assertIn(f"-v {request.host_worktree_path}:{request.container_worktree_path}", command_text)
            self.assertIn(f"-v {launch.worker_root}:/runtime", command_text)
            self.assertIn(f"-v {launch.host_auth_home_path}:/codex-home", command_text)
            self.assertIn(f"-w {request.container_worktree_path}", command_text)

            runtime.cleanup(launch)

    def test_cleanup_preserves_mount_sources_while_container_is_running(self) -> None:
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
                prompt="OK",
            )
            launch = runtime.prepare(request)

            def fake_run_command(parts: list[str] | tuple[str, ...], cwd: Path | None = None) -> CommandResult:
                command = tuple(str(part) for part in parts)
                if command[:3] == ("docker", "inspect", "--format"):
                    return CommandResult(
                        command="docker inspect",
                        return_code=0,
                        stdout="running\n",
                        stderr="",
                    )
                return CommandResult(command=" ".join(command), return_code=0, stdout="", stderr="")

            with patch("swarm_orchestrator.runtime.real_worker.run_command", side_effect=fake_run_command):
                runtime.cleanup(launch)

            self.assertTrue(launch.prompt_file_path.exists())
            self.assertTrue(launch.request.host_worktree_path.exists())
            self.assertTrue(launch.host_auth_home_path.exists())
            self.assertTrue(launch.cleanup_skipped)
            self.assertIsNotNone(launch.cleanup_guard_reason)
            events = read_lifecycle_events(launch.lifecycle_path)
            self.assertIn("cleanup_blocked_container_running", events)
            runtime._cleanup_auth_home(launch.host_auth_home_path)

    def test_preflight_blocks_mismatched_container_workdir(self) -> None:
        def runner(parts: tuple[str | Path, ...], cwd: Path | None) -> CommandResult:
            command = tuple(str(part) for part in parts)
            if command[:2] == ("docker", "--version"):
                return CommandResult(
                    command="docker --version",
                    return_code=0,
                    stdout="Docker version 1.0.0\n",
                    stderr="",
                )
            return CommandResult(
                command="probe",
                return_code=0,
                stdout="PWD=/wrong\nGIT=1\nCODEX=1\nAUTH_ENV=1\nCODEX_HOME_VISIBLE=0\nCODEX_HOME_WRITABLE=0\nCODEX_HOME_EXEC_USABLE=0\n",
                stderr="",
            )

        preflight = DockerCodexRuntimePreflight(runner=runner)
        result = preflight.verify(
            (
                "docker",
                "run",
                "--rm",
                "-v",
                "/host:/workspace",
                "-v",
                "/host-parent:/desktop",
                "-w",
                "/desktop/.agent-worktrees/demo-worker",
                "codex-image:latest",
                "codex",
                "exec",
                "{prompt}",
            )
        )

        self.assertTrue(result.blocked)
        self.assertIn("Docker workdir mount verification failed", result.blocked_reason or "")


class _NoRemoveWorktreeRuntime(DummyAuthRuntime):
    def _remove_worktree(self, request: RealCodexWorkerRequest) -> None:
        return None


if __name__ == "__main__":
    unittest.main()
