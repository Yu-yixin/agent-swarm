from __future__ import annotations

from pathlib import Path
import unittest

from swarm_orchestrator.adapters.docker_preflight import DockerCodexRuntimePreflight
from swarm_orchestrator.commands import CommandResult


class DockerCodexRuntimePreflightTests(unittest.TestCase):
    def test_blocks_direct_host_command_template(self) -> None:
        preflight = DockerCodexRuntimePreflight(runner=self._unexpected_runner)
        result = preflight.verify(("codex", "exec", "{prompt}"))

        self.assertTrue(result.blocked)
        self.assertFalse(result.docker_available)
        self.assertIn("Direct-host Codex fallback is disabled", result.blocked_reason or "")

    def test_reports_codex_missing_inside_container(self) -> None:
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
                stdout="PWD=/workspace\nGIT=1\nCODEX=0\nAUTH_ENV=1\nCODEX_HOME_VISIBLE=0\nCODEX_HOME_WRITABLE=0\nCODEX_HOME_EXEC_USABLE=0\n",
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
                "-w",
                "/workspace",
                "node:22-bullseye",
                "codex",
                "exec",
                "{prompt}",
            )
        )

        self.assertTrue(result.docker_available)
        self.assertTrue(result.image_configured)
        self.assertTrue(result.mount_verified)
        self.assertTrue(result.git_in_container)
        self.assertFalse(result.codex_in_container)
        self.assertTrue(result.auth_env_in_container)
        self.assertFalse(result.chatgpt_login_mount_visible)
        self.assertFalse(result.chatgpt_login_mount_writable)
        self.assertFalse(result.chatgpt_login_exec_usable)
        self.assertEqual(result.docker_image, "node:22-bullseye")
        self.assertEqual(result.blocked_reason, "codex is missing inside Docker image 'node:22-bullseye'.")

    def test_reports_auth_env_missing_after_git_and_codex_pass(self) -> None:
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
                stdout="PWD=/workspace\nGIT=1\nCODEX=1\nAUTH_ENV=0\nCODEX_HOME_VISIBLE=0\nCODEX_HOME_WRITABLE=0\nCODEX_HOME_EXEC_USABLE=0\n",
                stderr="",
            )

        preflight = DockerCodexRuntimePreflight(runner=runner)
        result = preflight.verify(
            (
                "docker",
                "run",
                "-v",
                "/host:/workspace",
                "-w",
                "/workspace",
                "codex-image:latest",
                "codex",
                "exec",
                "{prompt}",
            )
        )

        self.assertTrue(result.blocked)
        self.assertIn("Codex auth is missing inside the Docker container.", result.blocked_reason or "")

    def test_visible_read_only_chatgpt_login_mount_stays_blocked(self) -> None:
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
                stdout=(
                    "PWD=/workspace\nGIT=1\nCODEX=1\nAUTH_ENV=0\n"
                    "CODEX_HOME_VISIBLE=1\nCODEX_HOME_WRITABLE=0\nCODEX_HOME_EXEC_USABLE=0\n"
                ),
                stderr="",
            )

        preflight = DockerCodexRuntimePreflight(runner=runner)
        result = preflight.verify(
            (
                "docker",
                "run",
                "-v",
                "/host:/workspace",
                "-v",
                "/home/test/.codex:/root/.codex:ro",
                "-w",
                "/workspace",
                "codex-image:latest",
                "codex",
                "exec",
                "{prompt}",
            )
        )

        self.assertTrue(result.docker_available)
        self.assertTrue(result.codex_in_container)
        self.assertFalse(result.auth_env_in_container)
        self.assertTrue(result.chatgpt_login_mount_visible)
        self.assertFalse(result.chatgpt_login_mount_writable)
        self.assertFalse(result.chatgpt_login_exec_usable)
        self.assertTrue(result.blocked)
        self.assertIn("read-only or otherwise not writable", result.blocked_reason or "")

    def test_writable_chatgpt_login_mount_stays_blocked_without_explicit_allow(self) -> None:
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
                stdout=(
                    "PWD=/workspace\nGIT=1\nCODEX=1\nAUTH_ENV=0\n"
                    "CODEX_HOME_VISIBLE=1\nCODEX_HOME_WRITABLE=1\nCODEX_HOME_EXEC_USABLE=0\n"
                ),
                stderr="",
            )

        preflight = DockerCodexRuntimePreflight(runner=runner)
        result = preflight.verify(
            (
                "docker",
                "run",
                "-v",
                "/host:/workspace",
                "-v",
                "/home/test/.codex:/root/.codex",
                "-w",
                "/workspace",
                "codex-image:latest",
                "codex",
                "exec",
                "{prompt}",
            )
        )

        self.assertTrue(result.chatgpt_login_mount_visible)
        self.assertTrue(result.chatgpt_login_mount_writable)
        self.assertFalse(result.chatgpt_login_exec_usable)
        self.assertTrue(result.blocked)
        self.assertIn("not explicitly allowed", result.blocked_reason or "")

    def test_writable_login_mount_can_clear_preflight_when_explicitly_allowed(self) -> None:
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
                stdout=(
                    "PWD=/workspace\nGIT=1\nCODEX=1\nAUTH_ENV=0\n"
                    "CODEX_HOME_VISIBLE=1\nCODEX_HOME_WRITABLE=1\nCODEX_HOME_EXEC_USABLE=1\n"
                ),
                stderr="",
            )

        preflight = DockerCodexRuntimePreflight(runner=runner)
        result = preflight.verify(
            (
                "docker",
                "run",
                "-v",
                "/host:/workspace",
                "-v",
                "/home/test/.codex:/root/.codex",
                "-e",
                "CODEX_ALLOW_CHATGPT_LOGIN_MOUNT=1",
                "-w",
                "/workspace",
                "codex-image:latest",
                "codex",
                "exec",
                "{prompt}",
            )
        )

        self.assertTrue(result.chatgpt_login_mount_visible)
        self.assertTrue(result.chatgpt_login_mount_writable)
        self.assertTrue(result.chatgpt_login_exec_usable)
        self.assertIsNone(result.blocked_reason)

    def test_custom_codex_home_with_user_and_name_options_is_detected(self) -> None:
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
                stdout=(
                    "PWD=/workspace\nGIT=1\nCODEX=1\nAUTH_ENV=0\n"
                    "CODEX_HOME_VISIBLE=1\nCODEX_HOME_WRITABLE=1\nCODEX_HOME_EXEC_USABLE=1\n"
                ),
                stderr="",
            )

        preflight = DockerCodexRuntimePreflight(runner=runner)
        result = preflight.verify(
            (
                "docker",
                "run",
                "--rm",
                "--name",
                "swarm-demo",
                "--user",
                "1000:1000",
                "-e",
                "HOME=/tmp",
                "-e",
                "CODEX_HOME=/codex-home",
                "-e",
                "CODEX_ALLOW_CHATGPT_LOGIN_MOUNT=1",
                "-v",
                "/host:/workspace",
                "-v",
                "/auth:/codex-home",
                "-w",
                "/workspace",
                "codex-image:latest",
                "codex",
                "exec",
                "{prompt}",
            )
        )

        self.assertEqual(result.codex_home_path, "/codex-home")
        self.assertTrue(result.mount_verified)
        self.assertTrue(result.codex_in_container)
        self.assertTrue(result.chatgpt_login_exec_usable)
        self.assertIsNone(result.blocked_reason)

    def _unexpected_runner(self, parts: tuple[str | Path, ...], cwd: Path | None) -> CommandResult:
        raise AssertionError(f"unexpected runner call: {parts!r}")


if __name__ == "__main__":
    unittest.main()
