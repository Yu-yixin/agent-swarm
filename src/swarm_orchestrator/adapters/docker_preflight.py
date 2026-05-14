from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Sequence

from ..commands import CommandResult, run_command


AUTH_ENV_CANDIDATES = (
    "OPENAI_API_KEY",
    "OPENAI_ACCESS_TOKEN",
    "CODEX_API_KEY",
    "CODEX_AUTH_TOKEN",
)
CHATGPT_LOGIN_ALLOW_ENV = "CODEX_ALLOW_CHATGPT_LOGIN_MOUNT"
DEFAULT_CODEX_HOME = "/root/.codex"


@dataclass(slots=True)
class DockerRunConfiguration:
    docker_prefix: tuple[str, ...]
    image: str
    container_workdir: str | None
    codex_home_path: str


@dataclass(slots=True)
class DockerCodexPreflightResult:
    docker_available: bool
    image_configured: bool
    mount_verified: bool
    git_in_container: bool
    codex_in_container: bool
    auth_env_in_container: bool
    chatgpt_login_mount_visible: bool
    chatgpt_login_mount_writable: bool
    chatgpt_login_exec_usable: bool
    direct_host_fallback_disabled: bool
    blocked_reason: str | None
    docker_image: str | None = None
    container_workdir: str | None = None
    codex_home_path: str | None = None
    probe_command: str = ""
    probe_stdout: str = ""
    probe_stderr: str = ""

    @property
    def blocked(self) -> bool:
        return self.blocked_reason is not None


class DockerCodexRuntimePreflight:
    def __init__(
        self,
        *,
        runner: Callable[[Sequence[str | Path], Path | None], CommandResult] = run_command,
    ) -> None:
        self._runner = runner

    def verify(self, command: Sequence[str | Path]) -> DockerCodexPreflightResult:
        normalized = tuple(str(part) for part in command)
        configuration = self._parse_docker_run(normalized)
        if configuration is None:
            return DockerCodexPreflightResult(
                docker_available=False,
                image_configured=False,
                mount_verified=False,
                git_in_container=False,
                codex_in_container=False,
                auth_env_in_container=False,
                chatgpt_login_mount_visible=False,
                chatgpt_login_mount_writable=False,
                chatgpt_login_exec_usable=False,
                direct_host_fallback_disabled=True,
                blocked_reason=(
                    "Direct-host Codex fallback is disabled. Configure a Docker-based "
                    "`docker run ... codex ...` command_template."
                ),
                codex_home_path=None,
            )

        docker_check = self._runner(("docker", "--version"), None)
        if docker_check.return_code != 0:
            reason = docker_check.stderr.strip() or docker_check.stdout.strip() or "docker unavailable"
            return DockerCodexPreflightResult(
                docker_available=False,
                image_configured=True,
                mount_verified=False,
                git_in_container=False,
                codex_in_container=False,
                auth_env_in_container=False,
                chatgpt_login_mount_visible=False,
                chatgpt_login_mount_writable=False,
                chatgpt_login_exec_usable=False,
                direct_host_fallback_disabled=True,
                blocked_reason=f"Docker runtime unavailable: {reason}",
                docker_image=configuration.image,
                container_workdir=configuration.container_workdir,
                codex_home_path=configuration.codex_home_path,
                probe_command=docker_check.command,
                probe_stdout=docker_check.stdout,
                probe_stderr=docker_check.stderr,
            )

        probe_command = configuration.docker_prefix + (
            configuration.image,
            "bash",
            "-lc",
            self._probe_script(configuration.container_workdir, configuration.codex_home_path),
        )
        probe_result = self._runner(probe_command, None)
        if probe_result.return_code != 0:
            reason = probe_result.stderr.strip() or probe_result.stdout.strip() or "docker probe failed"
            return DockerCodexPreflightResult(
                docker_available=True,
                image_configured=True,
                mount_verified=False,
                git_in_container=False,
                codex_in_container=False,
                auth_env_in_container=False,
                chatgpt_login_mount_visible=False,
                chatgpt_login_mount_writable=False,
                chatgpt_login_exec_usable=False,
                direct_host_fallback_disabled=True,
                blocked_reason=(
                    f"Docker mount/workdir verification failed for image "
                    f"'{configuration.image}': {reason}"
                ),
                docker_image=configuration.image,
                container_workdir=configuration.container_workdir,
                codex_home_path=configuration.codex_home_path,
                probe_command=probe_result.command,
                probe_stdout=probe_result.stdout,
                probe_stderr=probe_result.stderr,
            )

        mount_verified = (
            configuration.container_workdir is None
            or f"PWD={configuration.container_workdir}" in probe_result.stdout
        )
        git_in_container = "GIT=1" in probe_result.stdout
        codex_in_container = "CODEX=1" in probe_result.stdout
        auth_env_in_container = "AUTH_ENV=1" in probe_result.stdout
        chatgpt_login_mount_visible = "CODEX_HOME_VISIBLE=1" in probe_result.stdout
        chatgpt_login_mount_writable = "CODEX_HOME_WRITABLE=1" in probe_result.stdout
        chatgpt_login_exec_usable = "CODEX_HOME_EXEC_USABLE=1" in probe_result.stdout

        blocked_reason: str | None = None
        if not mount_verified:
            blocked_reason = (
                "Docker workdir mount verification failed. "
                f"Expected PWD={configuration.container_workdir!s} inside the container."
            )
        elif not git_in_container:
            blocked_reason = f"git is missing inside Docker image '{configuration.image}'."
        elif not codex_in_container:
            blocked_reason = f"codex is missing inside Docker image '{configuration.image}'."
        elif auth_env_in_container or chatgpt_login_exec_usable:
            blocked_reason = None
        elif chatgpt_login_mount_visible and not chatgpt_login_mount_writable:
            blocked_reason = (
                "Codex auth is missing inside the Docker container. ChatGPT login mount is visible "
                f"at {configuration.codex_home_path} but is read-only or otherwise not writable, so `codex exec` is "
                "not usable on this machine."
            )
        elif chatgpt_login_mount_visible and chatgpt_login_mount_writable and not chatgpt_login_exec_usable:
            blocked_reason = (
                "Codex auth is missing inside the Docker container. ChatGPT login mount is writable "
                f"but not explicitly allowed. Set {CHATGPT_LOGIN_ALLOW_ENV}=1 to permit mounted "
                "login-state auth."
            )
        else:
            blocked_reason = (
                "Codex auth is missing inside the Docker container. Configure at least one auth env "
                f"({', '.join(AUTH_ENV_CANDIDATES)})."
            )

        return DockerCodexPreflightResult(
            docker_available=True,
            image_configured=True,
            mount_verified=mount_verified,
            git_in_container=git_in_container,
            codex_in_container=codex_in_container,
            auth_env_in_container=auth_env_in_container,
            chatgpt_login_mount_visible=chatgpt_login_mount_visible,
            chatgpt_login_mount_writable=chatgpt_login_mount_writable,
            chatgpt_login_exec_usable=chatgpt_login_exec_usable,
            direct_host_fallback_disabled=True,
            blocked_reason=blocked_reason,
            docker_image=configuration.image,
            container_workdir=configuration.container_workdir,
            codex_home_path=configuration.codex_home_path,
            probe_command=probe_result.command,
            probe_stdout=probe_result.stdout,
            probe_stderr=probe_result.stderr,
        )

    def _parse_docker_run(self, command: tuple[str, ...]) -> DockerRunConfiguration | None:
        if not command or command[0] != "docker":
            return None
        if len(command) < 3 or command[1] != "run":
            return None

        options_with_values = {
            "-v",
            "--volume",
            "-w",
            "--workdir",
            "-e",
            "--env",
            "--mount",
            "--env-file",
            "-u",
            "--user",
            "--name",
        }
        docker_prefix: list[str] = ["docker", "run"]
        container_workdir: str | None = None
        codex_home_path = DEFAULT_CODEX_HOME
        index = 2
        while index < len(command):
            token = command[index]
            if token in options_with_values:
                if index + 1 >= len(command):
                    return None
                value = command[index + 1]
                docker_prefix.extend((token, value))
                if token in {"-w", "--workdir"}:
                    container_workdir = value
                if token in {"-e", "--env"}:
                    codex_home_path = self._parse_codex_home_value(value, codex_home_path)
                index += 2
                continue
            if token.startswith("--volume=") or token.startswith("--mount="):
                docker_prefix.append(token)
                index += 1
                continue
            if token.startswith("--workdir="):
                docker_prefix.append(token)
                container_workdir = token.split("=", 1)[1]
                index += 1
                continue
            if token.startswith("--env=") or token.startswith("--env-file="):
                docker_prefix.append(token)
                if token.startswith("--env="):
                    codex_home_path = self._parse_codex_home_value(token.split("=", 1)[1], codex_home_path)
                index += 1
                continue
            if token.startswith("-w") and token != "-w":
                docker_prefix.append(token)
                container_workdir = token[2:]
                index += 1
                continue
            if token.startswith("-u") and token != "-u":
                docker_prefix.append(token)
                index += 1
                continue
            if token.startswith("-v") and token != "-v":
                docker_prefix.append(token)
                index += 1
                continue
            if token.startswith("-e") and token != "-e":
                docker_prefix.append(token)
                codex_home_path = self._parse_codex_home_value(token[2:], codex_home_path)
                index += 1
                continue
            if token.startswith("--"):
                docker_prefix.append(token)
                index += 1
                continue
            return DockerRunConfiguration(
                docker_prefix=tuple(docker_prefix),
                image=token,
                container_workdir=container_workdir,
                codex_home_path=codex_home_path,
            )
        return None

    def _parse_codex_home_value(self, value: str, current: str) -> str:
        if not value.startswith("CODEX_HOME="):
            return current
        configured = value.split("=", 1)[1].strip()
        return configured or current

    def _probe_script(self, container_workdir: str | None, codex_home_path: str) -> str:
        workdir_check = f"PWD={container_workdir}" if container_workdir else "PWD=$PWD"
        config_file = f"{codex_home_path}/config.toml"
        auth_file = f"{codex_home_path}/auth.json"
        return f"""
set -eu
printf '%s\\n' "{workdir_check}"
if command -v git >/dev/null 2>&1; then echo GIT=1; else echo GIT=0; fi
if command -v codex >/dev/null 2>&1; then echo CODEX=1; else echo CODEX=0; fi
if env | grep -Eq '^({'|'.join(AUTH_ENV_CANDIDATES)})='; then echo AUTH_ENV=1; else echo AUTH_ENV=0; fi
if test -f "{config_file}" && test -f "{auth_file}"; then echo CODEX_HOME_VISIBLE=1; else echo CODEX_HOME_VISIBLE=0; fi
if test -w "{codex_home_path}"; then echo CODEX_HOME_WRITABLE=1; else echo CODEX_HOME_WRITABLE=0; fi
if test -f "{config_file}" && test -f "{auth_file}" && test -w "{codex_home_path}" && env | grep -Eq '^{CHATGPT_LOGIN_ALLOW_ENV}=1$'; then echo CODEX_HOME_EXEC_USABLE=1; else echo CODEX_HOME_EXEC_USABLE=0; fi
"""
