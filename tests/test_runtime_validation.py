from __future__ import annotations

import json
import shutil
import subprocess
import tempfile
from pathlib import Path
import unittest
from unittest.mock import patch

from swarm_orchestrator.commands import CommandResult
from swarm_orchestrator.runtime import (
    RealCodexWorkerLaunch,
    RealCodexWorkerRequest,
    RealCodexWorkerValidationRunner,
    RealCodexWorkerResultValidator,
    RuntimeFailureCode,
)


def init_repo(path: Path) -> None:
    subprocess.run(["git", "init", "-b", "main", path], check=True, capture_output=True, text=True)
    subprocess.run(["git", "-C", path, "config", "user.name", "Test User"], check=True)
    subprocess.run(["git", "-C", path, "config", "user.email", "test@example.com"], check=True)
    (path / "README.md").write_text("hello\n", encoding="utf-8")
    subprocess.run(["git", "-C", path, "add", "."], check=True)
    subprocess.run(["git", "-C", path, "commit", "-m", "init"], check=True, capture_output=True, text=True)


class FakeRuntime:
    def __init__(self, root: Path, scenario: str) -> None:
        self._root = root
        self._scenario = scenario

    def prepare(self, request: RealCodexWorkerRequest) -> RealCodexWorkerLaunch:
        request.host_worktree_path.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(
            [
                "git",
                "-C",
                request.repo_path,
                "worktree",
                "add",
                "-b",
                request.worker_branch,
                request.host_worktree_path,
                request.base_branch,
            ],
            check=True,
            capture_output=True,
            text=True,
        )

        worker_root = request.output_root / request.task_id
        worker_root.mkdir(parents=True, exist_ok=True)
        lifecycle_path = worker_root / "worker-lifecycle.jsonl"
        lifecycle_path.write_text("", encoding="utf-8")
        stdout_log_path = worker_root / "worker-stdout.log"
        stderr_log_path = worker_root / "worker-stderr.log"
        codex_last_message_path = worker_root / "codex-last-message.txt"
        codex_exit_code_path = worker_root / "codex-exit-code.txt"
        runtime_contract_path = worker_root / "worker-runtime-contract.json"
        runtime_contract_path.write_text("{}", encoding="utf-8")
        prompt_file_path = worker_root / request.prompt_file_name
        prompt_file_path.write_text(request.prompt, encoding="utf-8")
        preflight_result_path = worker_root / "docker-preflight.json"
        host_auth_home_path = self._root / "auth-home"
        host_auth_home_path.mkdir()
        (host_auth_home_path / "auth.json").write_text("{}", encoding="utf-8")
        (host_auth_home_path / "config.toml").write_text("", encoding="utf-8")

        blocked_reason = None
        if self._scenario == "readonly-auth":
            blocked_reason = (
                "Codex auth is missing inside the Docker container. ChatGPT login mount is visible "
                "at /codex-home but is read-only or otherwise not writable, so `codex exec` is not usable on this machine."
            )
        elif self._scenario == "writable-auth-without-allow":
            blocked_reason = (
                "Codex auth is missing inside the Docker container. ChatGPT login mount is writable "
                "but not explicitly allowed. Set CODEX_ALLOW_CHATGPT_LOGIN_MOUNT=1 to permit mounted login-state auth."
            )
        preflight_result_path.write_text(
            json.dumps({"blocked_reason": blocked_reason}, indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )

        return RealCodexWorkerLaunch(
            request=request,
            worker_root=worker_root,
            container_name="swarm-hello-validation",
            worktree_git_file_path=request.host_worktree_path / ".git",
            original_worktree_git_file=(request.host_worktree_path / ".git").read_text(encoding="utf-8"),
            lifecycle_path=lifecycle_path,
            stdout_log_path=stdout_log_path,
            stderr_log_path=stderr_log_path,
            codex_last_message_path=codex_last_message_path,
            codex_exit_code_path=codex_exit_code_path,
            runtime_contract_path=runtime_contract_path,
            prompt_file_path=prompt_file_path,
            host_auth_home_path=host_auth_home_path,
            command=("docker", "run", "demo"),
            preflight_result_path=preflight_result_path,
            create_worktree_command="git worktree add",
            cleanup_worktree_commands=("git worktree remove", "git branch -D"),
        )

    def launch(self, launch: RealCodexWorkerLaunch) -> CommandResult:
        if self._scenario in {"readonly-auth", "writable-auth-without-allow"}:
            raise RuntimeError("preflight blocked")
        if self._scenario == "timeout":
            raise TimeoutError("Dockerized Codex worker timed out after 1 seconds.")
        if self._scenario == "container-failure":
            return CommandResult(command="docker run demo", return_code=125, stdout="", stderr="docker failed")
        if self._scenario == "codex-nonzero":
            launch.codex_exit_code_path.write_text("9\n", encoding="utf-8")
            return CommandResult(command="docker run demo", return_code=9, stdout="", stderr="codex failed")

        if self._scenario == "missing-artifact":
            launch.codex_exit_code_path.write_text("0\n", encoding="utf-8")
            return CommandResult(command="docker run demo", return_code=0, stdout="", stderr="")

        self._write_valid_artifact(launch)
        launch.codex_exit_code_path.write_text("0\n", encoding="utf-8")
        if self._scenario == "dirty-worktree":
            (launch.request.host_worktree_path / "extra.txt").write_text("dirty\n", encoding="utf-8")
        return CommandResult(command="docker run demo", return_code=0, stdout="", stderr="")

    def cleanup(self, launch: RealCodexWorkerLaunch) -> None:
        if launch.prompt_file_path.exists():
            launch.prompt_file_path.unlink()
        subprocess.run(
            [
                "git",
                "-C",
                launch.request.repo_path,
                "worktree",
                "remove",
                "--force",
                launch.request.host_worktree_path,
            ],
            check=False,
            capture_output=True,
            text=True,
        )
        subprocess.run(
            ["git", "-C", launch.request.repo_path, "branch", "-D", launch.request.worker_branch],
            check=False,
            capture_output=True,
            text=True,
        )
        shutil.rmtree(launch.host_auth_home_path, ignore_errors=True)

    def _write_valid_artifact(self, launch: RealCodexWorkerLaunch) -> None:
        head_sha = subprocess.run(
            ["git", "-C", launch.request.host_worktree_path, "rev-parse", "HEAD"],
            check=True,
            capture_output=True,
            text=True,
        ).stdout.strip()
        artifact_path = launch.worker_root / launch.request.expected_artifact_name
        artifact_path.write_text(
            "\n".join(
                (
                    "status: success",
                    f"worker_id: {launch.request.worker_id}",
                    f"task_id: {launch.request.task_id}",
                    f"commit_sha: {head_sha}",
                    "summary: codex worker executed successfully",
                    "artifacts:",
                    f"  - {launch.request.expected_artifact_name}",
                    "",
                )
            ),
            encoding="utf-8",
        )


class RealCodexWorkerValidationTests(unittest.TestCase):
    def test_writable_mount_with_allow_succeeds(self) -> None:
        result = self._run_scenario("success")

        self.assertTrue(result.ok)
        self.assertIsNone(result.failure_code)
        self.assertFalse(result.cleanup.worktree_exists_after_cleanup)
        self.assertFalse(result.cleanup.prompt_file_exists_after_cleanup)
        self.assertFalse(result.cleanup.auth_home_exists_after_cleanup)

    def test_read_only_mount_reports_auth_failure(self) -> None:
        result = self._run_scenario("readonly-auth")

        self.assertFalse(result.ok)
        self.assertEqual(result.failure_code, RuntimeFailureCode.AUTH_FAILURE)

    def test_writable_mount_without_allow_reports_auth_failure(self) -> None:
        result = self._run_scenario("writable-auth-without-allow")

        self.assertFalse(result.ok)
        self.assertEqual(result.failure_code, RuntimeFailureCode.AUTH_FAILURE)

    def test_missing_artifact_reports_artifact_missing(self) -> None:
        result = self._run_scenario("missing-artifact")

        self.assertFalse(result.ok)
        self.assertEqual(result.failure_code, RuntimeFailureCode.ARTIFACT_MISSING)

    def test_dirty_worktree_reports_git_dirty(self) -> None:
        result = self._run_scenario("dirty-worktree")

        self.assertFalse(result.ok)
        self.assertEqual(result.failure_code, RuntimeFailureCode.GIT_DIRTY)

    def test_codex_nonzero_reports_exec_failure(self) -> None:
        result = self._run_scenario("codex-nonzero")

        self.assertFalse(result.ok)
        self.assertEqual(result.failure_code, RuntimeFailureCode.CODEX_EXEC_FAILURE)

    def test_container_failure_without_codex_exit_code_is_distinguished(self) -> None:
        result = self._run_scenario("container-failure")

        self.assertFalse(result.ok)
        self.assertEqual(result.failure_code, RuntimeFailureCode.CONTAINER_FAILURE)

    def test_timeout_is_distinguished(self) -> None:
        result = self._run_scenario("timeout")

        self.assertFalse(result.ok)
        self.assertEqual(result.failure_code, RuntimeFailureCode.TIMEOUT)

    def test_failed_docker_ps_probe_does_not_report_live_container(self) -> None:
        validator = RealCodexWorkerResultValidator()

        with patch(
            "swarm_orchestrator.runtime.result_validation.run_command",
            return_value=CommandResult(
                command="docker ps --filter name=swarm-hello-validation --format {{.Names}}",
                return_code=1,
                stdout="docker unavailable\n",
                stderr="",
            ),
        ):
            docker_ps_output = validator._docker_ps(_LaunchStub(container_name="swarm-hello-validation"))

        self.assertEqual(docker_ps_output, "")

    def _run_scenario(self, scenario: str):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            repo_path = root / "repo"
            output_root = root / "runs"
            init_repo(repo_path)
            request = RealCodexWorkerRequest(
                repo_path=repo_path,
                base_branch="main",
                docker_image="agent-swarm-codex-runtime:local",
                output_root=output_root,
                prompt="Create agent_result.yaml and exit successfully.",
            )
            runner = RealCodexWorkerValidationRunner(runtime=FakeRuntime(root, scenario))
            return runner.run(request)


if __name__ == "__main__":
    unittest.main()


class _LaunchStub:
    def __init__(self, *, container_name: str) -> None:
        self.container_name = container_name
