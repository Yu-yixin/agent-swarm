from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

from ..adapters.docker_preflight import CHATGPT_LOGIN_ALLOW_ENV, DockerCodexRuntimePreflight
from ..commands import CommandResult, run_command, shell_join


AUTH_SOURCE_FILES = ("auth.json", "config.toml")
LIVE_CONTAINER_STATES = frozenset({"created", "running", "restarting", "paused"})


@dataclass(slots=True)
class RealCodexWorkerRequest:
    repo_path: Path
    base_branch: str
    docker_image: str
    output_root: Path
    prompt: str
    worker_id: str = "W01"
    task_id: str = "hello_validation"
    worker_dirname: str = "demo-worker"
    worker_branch: str = "agent/W01-hello-validation"
    workspace_path: str = "/workspace"
    desktop_path: str = "/desktop"
    runtime_path: str = "/runtime"
    codex_home_path: str = "/codex-home"
    dependency_input_host_path: Path | None = None
    dependency_input_path: str = "/dependency-inputs"
    prompt_file_name: str = "prompt.txt"
    expected_artifact_name: str = "agent_result.yaml"
    timeout_seconds: int = 300

    @property
    def host_worktree_path(self) -> Path:
        return self.repo_path.parent / ".agent-worktrees" / self.worker_dirname

    @property
    def container_worktree_path(self) -> str:
        return f"{self.desktop_path}/.agent-worktrees/{self.worker_dirname}"


@dataclass(slots=True)
class RuntimeMount:
    source: Path
    destination: str
    read_only: bool = False


@dataclass(slots=True)
class RealCodexWorkerLaunch:
    request: RealCodexWorkerRequest
    worker_root: Path
    container_name: str
    worktree_git_file_path: Path
    original_worktree_git_file: str
    lifecycle_path: Path
    stdout_log_path: Path
    stderr_log_path: Path
    codex_last_message_path: Path
    codex_exit_code_path: Path
    runtime_contract_path: Path
    prompt_file_path: Path
    host_auth_home_path: Path
    command: tuple[str, ...]
    preflight_result_path: Path
    create_worktree_command: str
    cleanup_worktree_commands: tuple[str, ...]
    mounts: tuple[RuntimeMount, ...] = ()
    cleanup_guard_reason: str | None = None
    cleanup_skipped: bool = False


class RealCodexWorkerRuntime:
    def __init__(self, *, preflight: DockerCodexRuntimePreflight | None = None) -> None:
        self._preflight = preflight or DockerCodexRuntimePreflight()

    def prepare(self, request: RealCodexWorkerRequest) -> RealCodexWorkerLaunch:
        worker_root = request.output_root / request.task_id
        if worker_root.exists():
            shutil.rmtree(worker_root)
        worker_root.mkdir(parents=True, exist_ok=True)

        lifecycle_path = worker_root / "worker-lifecycle.jsonl"
        stdout_log_path = worker_root / "worker-stdout.log"
        stderr_log_path = worker_root / "worker-stderr.log"
        codex_last_message_path = worker_root / "codex-last-message.txt"
        codex_exit_code_path = worker_root / "codex-exit-code.txt"
        runtime_contract_path = worker_root / "worker-runtime-contract.json"
        prompt_file_path = worker_root / request.prompt_file_name
        preflight_result_path = worker_root / "docker-preflight.json"

        host_auth_home_path = Path(tempfile.mkdtemp(prefix="codex-home-"))
        container_name = f"swarm-{request.task_id}"
        try:
            self._copy_auth_home(host_auth_home_path)

            self._record_lifecycle(
                lifecycle_path,
                event="auth_home_prepared",
                message="Prepared isolated writable CODEX_HOME copy.",
                data={"codex_home_path": str(host_auth_home_path)},
            )

            self._create_worktree(request, lifecycle_path)
            git_file_path = request.host_worktree_path / ".git"
            original_worktree_git_file = git_file_path.read_text(encoding="utf-8")
            git_file_path.write_text(
                f"gitdir: {request.workspace_path}/.git/worktrees/{request.worker_dirname}\n",
                encoding="utf-8",
            )
            self._record_lifecycle(
                lifecycle_path,
                event="worktree_gitdir_rewritten",
                message="Rewrote worktree .git pointer for container-visible paths.",
                data={"git_file": str(git_file_path)},
            )
            prompt_file_path.write_text(request.prompt, encoding="utf-8")
            self._record_lifecycle(
                lifecycle_path,
                event="prompt_written",
                message="Worker prompt file prepared.",
                data={"prompt_file": prompt_file_path.name},
            )

            contract_payload = {
                "worker_id": request.worker_id,
                "task_id": request.task_id,
                "workspace_path": request.workspace_path,
                "worktree_path": request.container_worktree_path,
                "dependency_input_path": request.dependency_input_path if request.dependency_input_host_path else None,
                "prompt_file": request.prompt_file_name,
                "expected_artifact": request.expected_artifact_name,
            }
            runtime_contract_path.write_text(
                json.dumps(contract_payload, indent=2, sort_keys=True) + "\n",
                encoding="utf-8",
            )

            command = self._build_command(
                request,
                worker_root,
                host_auth_home_path,
                codex_last_message_path,
                codex_exit_code_path,
                container_name,
            )
            mounts = self._build_mounts(request, worker_root, host_auth_home_path)
        except Exception:
            self._cleanup_auth_home(host_auth_home_path)
            self._remove_worktree(request)
            raise

        return RealCodexWorkerLaunch(
            request=request,
            worker_root=worker_root,
            container_name=container_name,
            worktree_git_file_path=git_file_path,
            original_worktree_git_file=original_worktree_git_file,
            lifecycle_path=lifecycle_path,
            stdout_log_path=stdout_log_path,
            stderr_log_path=stderr_log_path,
            codex_last_message_path=codex_last_message_path,
            codex_exit_code_path=codex_exit_code_path,
            runtime_contract_path=runtime_contract_path,
            prompt_file_path=prompt_file_path,
            host_auth_home_path=host_auth_home_path,
            command=command,
            preflight_result_path=preflight_result_path,
            create_worktree_command=shell_join(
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
                ]
            ),
            cleanup_worktree_commands=(
                shell_join(
                    [
                        "git",
                        "-C",
                        request.repo_path,
                        "worktree",
                        "remove",
                        "--force",
                        request.host_worktree_path,
                    ]
                ),
                shell_join(["git", "-C", request.repo_path, "branch", "-D", request.worker_branch]),
            ),
            mounts=mounts,
        )

    def launch(self, launch: RealCodexWorkerLaunch) -> CommandResult:
        missing_mounts = self._missing_mounts(launch.mounts)
        if missing_mounts:
            reason = self._format_missing_mount_reason(
                task_id=launch.request.task_id,
                container_name=launch.container_name,
                mounts=launch.mounts,
                missing_mounts=missing_mounts,
            )
            self._write_preflight_result(
                launch,
                blocked_reason=reason,
                missing_mounts=missing_mounts,
            )
            self._record_lifecycle(
                launch.lifecycle_path,
                event="mount_source_missing",
                message="Docker mount source is missing before worker launch.",
                data={
                    "task_id": launch.request.task_id,
                    "container_name": launch.container_name,
                    "missing_paths": [str(mount.source) for mount in missing_mounts],
                    "mounts": self._serialize_mounts(launch.mounts),
                },
            )
            raise RuntimeError(reason)

        preflight_result = self._preflight.verify(launch.command)
        self._write_preflight_result(
            launch,
            preflight_result=preflight_result,
        )
        if preflight_result.blocked:
            self._record_lifecycle(
                launch.lifecycle_path,
                event="preflight_blocked",
                message="Docker preflight blocked worker launch.",
                data={"blocked_reason": preflight_result.blocked_reason},
            )
            raise RuntimeError(f"Docker Codex runtime preflight BLOCKED: {preflight_result.blocked_reason}")

        if not launch.prompt_file_path.exists():
            self._record_lifecycle(
                launch.lifecycle_path,
                event="prompt_missing",
                message="Worker prompt handoff file is missing before launch.",
                data={"prompt_file": str(launch.prompt_file_path)},
            )
            raise RuntimeError(f"Prompt handoff file is missing: {launch.prompt_file_path}")

        self._record_lifecycle(
            launch.lifecycle_path,
            event="agent_started",
            message="Launching Dockerized Codex worker.",
            data={"command": shell_join(launch.command)},
        )
        try:
            completed = subprocess.run(
                [str(part) for part in launch.command],
                capture_output=True,
                text=True,
                check=False,
                timeout=launch.request.timeout_seconds,
            )
        except subprocess.TimeoutExpired as exc:
            launch.stdout_log_path.write_text(exc.stdout or "", encoding="utf-8")
            launch.stderr_log_path.write_text(exc.stderr or "", encoding="utf-8")
            self._record_lifecycle(
                launch.lifecycle_path,
                event="agent_timeout",
                message="Dockerized Codex worker timed out.",
                data={"timeout_seconds": launch.request.timeout_seconds},
            )
            raise TimeoutError(
                f"Dockerized Codex worker timed out after {launch.request.timeout_seconds} seconds."
            ) from exc

        command_result = CommandResult(
            command=shell_join(launch.command),
            return_code=completed.returncode,
            stdout=completed.stdout,
            stderr=completed.stderr,
        )
        launch.stdout_log_path.write_text(command_result.stdout, encoding="utf-8")
        launch.stderr_log_path.write_text(command_result.stderr, encoding="utf-8")
        self._record_lifecycle(
            launch.lifecycle_path,
            event="agent_exited",
            message="Dockerized Codex worker finished.",
            data={"return_code": command_result.return_code},
        )
        return command_result

    def cleanup(self, launch: RealCodexWorkerLaunch) -> None:
        container_status = self._container_status(launch.container_name)
        if container_status in LIVE_CONTAINER_STATES:
            missing_mounts = self._missing_mounts(launch.mounts)
            launch.cleanup_skipped = True
            launch.cleanup_guard_reason = self._format_cleanup_blocked_reason(
                task_id=launch.request.task_id,
                container_name=launch.container_name,
                container_status=container_status,
                mounts=launch.mounts,
                missing_mounts=missing_mounts,
            )
            self._record_lifecycle(
                launch.lifecycle_path,
                event="cleanup_blocked_container_running",
                message="Skipped cleanup because the Docker worker container is still running.",
                data={
                    "task_id": launch.request.task_id,
                    "container_name": launch.container_name,
                    "container_status": container_status,
                    "missing_paths": [str(mount.source) for mount in missing_mounts],
                    "mounts": self._serialize_mounts(launch.mounts),
                },
            )
            return

        if launch.prompt_file_path.exists():
            launch.prompt_file_path.unlink()
            self._record_lifecycle(
                launch.lifecycle_path,
                event="prompt_cleaned",
                message="Removed transient prompt file.",
            )

        if launch.request.host_worktree_path.exists():
            launch.worktree_git_file_path.write_text(launch.original_worktree_git_file, encoding="utf-8")
            self._record_lifecycle(
                launch.lifecycle_path,
                event="worktree_gitdir_restored",
                message="Restored host worktree .git pointer.",
                data={"git_file": str(launch.worktree_git_file_path)},
            )
            self._remove_worktree(launch.request)
            self._record_lifecycle(
                launch.lifecycle_path,
                event="worktree_removed",
                message="Removed worker worktree.",
                data={"worktree_path": str(launch.request.host_worktree_path)},
            )

        delete_branch = run_command(
            ["git", "-C", launch.request.repo_path, "branch", "-D", launch.request.worker_branch]
        )
        branch_removed = delete_branch.return_code == 0
        self._record_lifecycle(
            launch.lifecycle_path,
            event="branch_removed",
            message="Removed worker branch.",
            data={"branch": launch.request.worker_branch, "removed": branch_removed},
        )

        if launch.host_auth_home_path.exists():
            self._cleanup_auth_home(launch.host_auth_home_path)
            self._record_lifecycle(
                launch.lifecycle_path,
                event="auth_home_removed",
                message="Removed isolated writable CODEX_HOME copy.",
            )

    def _build_command(
        self,
        request: RealCodexWorkerRequest,
        worker_root: Path,
        auth_home_path: Path,
        codex_last_message_path: Path,
        codex_exit_code_path: Path,
        container_name: str,
    ) -> tuple[str, ...]:
        uid_gid = f"{os.getuid()}:{os.getgid()}"
        runtime_script = (
            f"cd {request.container_worktree_path} && "
            "head_sha=$(git rev-parse HEAD) && "
            f"prompt=$(cat {request.runtime_path}/{request.prompt_file_name}) && "
            "codex exec "
            "--ephemeral "
            "--dangerously-bypass-approvals-and-sandbox "
            "--skip-git-repo-check "
            "--json "
            f"-C {request.container_worktree_path} "
            f"--add-dir {request.runtime_path} "
            f"-o {request.runtime_path}/{codex_last_message_path.name} "
            "\"$prompt\"; status=$?; "
            f"if [ \"$status\" -eq 0 ] && [ ! -f {request.runtime_path}/{request.expected_artifact_name} ]; then "
            f"cat > {request.runtime_path}/{request.expected_artifact_name} <<EOF\n"
            "status: success\n"
            f"worker_id: {request.worker_id}\n"
            f"task_id: {request.task_id}\n"
            "commit_sha: ${head_sha}\n"
            "summary: codex worker executed successfully\n"
            "artifacts:\n"
            f"  - {request.expected_artifact_name}\n"
            "EOF\n"
            "fi; "
            "printf '%s\\n' \"$status\" > "
            f"{request.runtime_path}/{codex_exit_code_path.name}; exit \"$status\""
        )
        command = [
            "docker",
            "run",
            "--rm",
            "--name",
            container_name,
            "--user",
            uid_gid,
            "-e",
            "HOME=/tmp",
            "-e",
            f"CODEX_HOME={request.codex_home_path}",
            "-e",
            f"{CHATGPT_LOGIN_ALLOW_ENV}=1",
            "-v",
            f"{request.repo_path / '.git'}:{request.workspace_path}/.git:ro",
            "-v",
            f"{request.host_worktree_path}:{request.container_worktree_path}",
            "-v",
            f"{worker_root}:{request.runtime_path}",
            "-v",
            f"{auth_home_path}:{request.codex_home_path}",
        ]
        if request.dependency_input_host_path is not None:
            command.extend(
                [
                    "-v",
                    f"{request.dependency_input_host_path}:{request.dependency_input_path}:ro",
                ]
            )
        command.extend(
            [
                "-w",
                request.container_worktree_path,
                request.docker_image,
                "bash",
                "-lc",
                runtime_script,
            ]
        )
        return tuple(command)

    def _build_mounts(
        self,
        request: RealCodexWorkerRequest,
        worker_root: Path,
        auth_home_path: Path,
    ) -> tuple[RuntimeMount, ...]:
        mounts = [
            RuntimeMount(source=request.repo_path / ".git", destination=f"{request.workspace_path}/.git", read_only=True),
            RuntimeMount(source=request.host_worktree_path, destination=request.container_worktree_path),
            RuntimeMount(source=worker_root, destination=request.runtime_path),
            RuntimeMount(source=auth_home_path, destination=request.codex_home_path),
        ]
        if request.dependency_input_host_path is not None:
            mounts.append(
                RuntimeMount(
                    source=request.dependency_input_host_path,
                    destination=request.dependency_input_path,
                    read_only=True,
                )
            )
        return tuple(mounts)

    def _copy_auth_home(self, destination: Path) -> None:
        source_root = Path.home() / ".codex"
        for name in AUTH_SOURCE_FILES:
            source_path = source_root / name
            if not source_path.exists():
                raise RuntimeError(f"Required Codex auth file is missing: {source_path}")
            shutil.copy2(source_path, destination / name)

    def _cleanup_auth_home(self, path: Path) -> None:
        if path.exists():
            shutil.rmtree(path, ignore_errors=True)

    def _write_preflight_result(
        self,
        launch: RealCodexWorkerLaunch,
        *,
        preflight_result: object | None = None,
        blocked_reason: str | None = None,
        missing_mounts: tuple[RuntimeMount, ...] = (),
    ) -> None:
        if preflight_result is None:
            payload = {
                "docker_available": False,
                "image_configured": True,
                "mount_verified": False,
                "git_in_container": False,
                "codex_in_container": False,
                "auth_env_in_container": False,
                "chatgpt_login_mount_visible": False,
                "chatgpt_login_mount_writable": False,
                "chatgpt_login_exec_usable": False,
                "direct_host_fallback_disabled": True,
                "blocked_reason": blocked_reason,
                "docker_image": launch.request.docker_image,
                "container_workdir": launch.request.container_worktree_path,
                "probe_command": "",
                "probe_stdout": "",
                "probe_stderr": "",
            }
        else:
            payload = {
                "docker_available": preflight_result.docker_available,
                "image_configured": preflight_result.image_configured,
                "mount_verified": preflight_result.mount_verified,
                "git_in_container": preflight_result.git_in_container,
                "codex_in_container": preflight_result.codex_in_container,
                "auth_env_in_container": preflight_result.auth_env_in_container,
                "chatgpt_login_mount_visible": preflight_result.chatgpt_login_mount_visible,
                "chatgpt_login_mount_writable": preflight_result.chatgpt_login_mount_writable,
                "chatgpt_login_exec_usable": preflight_result.chatgpt_login_exec_usable,
                "direct_host_fallback_disabled": preflight_result.direct_host_fallback_disabled,
                "blocked_reason": preflight_result.blocked_reason,
                "docker_image": preflight_result.docker_image,
                "container_workdir": preflight_result.container_workdir,
                "probe_command": preflight_result.probe_command,
                "probe_stdout": preflight_result.probe_stdout,
                "probe_stderr": preflight_result.probe_stderr,
            }

        payload["missing_mount_sources"] = [str(mount.source) for mount in missing_mounts]
        payload["mounts"] = self._serialize_mounts(launch.mounts)
        launch.preflight_result_path.write_text(
            json.dumps(payload, indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )

    def _missing_mounts(self, mounts: tuple[RuntimeMount, ...]) -> tuple[RuntimeMount, ...]:
        return tuple(mount for mount in mounts if not mount.source.exists())

    def _serialize_mounts(self, mounts: tuple[RuntimeMount, ...]) -> list[dict[str, object]]:
        return [
            {
                "source": str(mount.source),
                "destination": mount.destination,
                "read_only": mount.read_only,
            }
            for mount in mounts
        ]

    def _format_mounts(self, mounts: tuple[RuntimeMount, ...]) -> str:
        formatted: list[str] = []
        for mount in mounts:
            suffix = ":ro" if mount.read_only else ""
            formatted.append(f"{mount.source}->{mount.destination}{suffix}")
        return "[" + ", ".join(formatted) + "]"

    def _format_missing_mount_reason(
        self,
        *,
        task_id: str,
        container_name: str,
        mounts: tuple[RuntimeMount, ...],
        missing_mounts: tuple[RuntimeMount, ...],
    ) -> str:
        missing_paths = ", ".join(str(mount.source) for mount in missing_mounts)
        return (
            "Docker worker mount source is missing before launch: "
            f"task_id={task_id} container_name={container_name} missing_path={missing_paths} "
            f"mounts={self._format_mounts(mounts)}"
        )

    def _format_cleanup_blocked_reason(
        self,
        *,
        task_id: str,
        container_name: str,
        container_status: str,
        mounts: tuple[RuntimeMount, ...],
        missing_mounts: tuple[RuntimeMount, ...],
    ) -> str:
        missing_paths = ", ".join(str(mount.source) for mount in missing_mounts) or "<none>"
        return (
            "Skipped cleanup because the Docker worker container is still running: "
            f"task_id={task_id} container_name={container_name} container_status={container_status} "
            f"missing_path={missing_paths} mounts={self._format_mounts(mounts)}"
        )

    def _container_status(self, container_name: str) -> str | None:
        result = run_command(["docker", "inspect", "--format", "{{.State.Status}}", container_name])
        if result.return_code != 0:
            return None
        status = result.stdout.strip()
        return status or None

    def _create_worktree(self, request: RealCodexWorkerRequest, lifecycle_path: Path) -> None:
        if request.host_worktree_path.exists():
            raise RuntimeError(f"Worker worktree path already exists: {request.host_worktree_path}")

        existing_branch = run_command(
            ["git", "-C", request.repo_path, "show-ref", "--verify", f"refs/heads/{request.worker_branch}"]
        )
        if existing_branch.return_code == 0:
            raise RuntimeError(f"Worker branch already exists: {request.worker_branch}")

        request.host_worktree_path.parent.mkdir(parents=True, exist_ok=True)
        create_result = run_command(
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
            ]
        )
        if create_result.return_code != 0:
            raise RuntimeError(create_result.stderr.strip() or "Failed to create worker worktree.")
        self._record_lifecycle(
            lifecycle_path,
            event="worktree_created",
            message="Created isolated worker worktree.",
            data={
                "worktree_path": str(request.host_worktree_path),
                "branch": request.worker_branch,
            },
        )

    def _remove_worktree(self, request: RealCodexWorkerRequest) -> None:
        run_command(
            [
                "git",
                "-C",
                request.repo_path,
                "worktree",
                "remove",
                "--force",
                request.host_worktree_path,
            ]
        )

    def _record_lifecycle(
        self,
        path: Path,
        *,
        event: str,
        message: str,
        data: dict[str, object] | None = None,
    ) -> None:
        payload = {
            "timestamp": datetime.now(UTC).isoformat(),
            "event": event,
            "message": message,
            "data": data or {},
        }
        with path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(payload, sort_keys=True) + "\n")
