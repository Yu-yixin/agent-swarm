from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path
import threading

from swarm_orchestrator.adapters.docker_preflight import DockerCodexPreflightResult
from swarm_orchestrator.commands import CommandResult
from swarm_orchestrator.runtime import RealCodexWorkerLaunch, RealCodexWorkerRequest, RealCodexWorkerRuntime


def init_repo(path: Path) -> None:
    subprocess.run(["git", "init", "-b", "main", path], check=True, capture_output=True, text=True)
    subprocess.run(["git", "-C", path, "config", "user.name", "Test User"], check=True)
    subprocess.run(["git", "-C", path, "config", "user.email", "test@example.com"], check=True)
    (path / "README.md").write_text("hello\n", encoding="utf-8")
    subprocess.run(["git", "-C", path, "add", "."], check=True)
    subprocess.run(["git", "-C", path, "commit", "-m", "init"], check=True, capture_output=True, text=True)


def allow_preflight_result() -> DockerCodexPreflightResult:
    return DockerCodexPreflightResult(
        docker_available=True,
        image_configured=True,
        mount_verified=True,
        git_in_container=True,
        codex_in_container=True,
        auth_env_in_container=False,
        chatgpt_login_mount_visible=True,
        chatgpt_login_mount_writable=True,
        chatgpt_login_exec_usable=True,
        direct_host_fallback_disabled=True,
        blocked_reason=None,
        docker_image="agent-swarm-codex-runtime:local",
        container_workdir="/desktop/.agent-worktrees/demo-worker",
        codex_home_path="/codex-home",
        probe_command="probe",
        probe_stdout="PWD=/desktop/.agent-worktrees/demo-worker\nGIT=1\nCODEX=1\nAUTH_ENV=0\nCODEX_HOME_VISIBLE=1\nCODEX_HOME_WRITABLE=1\nCODEX_HOME_EXEC_USABLE=1\n",
        probe_stderr="",
    )


def read_lifecycle_events(path: Path) -> list[str]:
    events: list[str] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        events.append(json.loads(line)["event"])
    return events


class DummyAuthRuntime(RealCodexWorkerRuntime):
    def _copy_auth_home(self, destination: Path) -> None:
        (destination / "auth.json").write_text("{}", encoding="utf-8")
        (destination / "config.toml").write_text("", encoding="utf-8")


class SimulatedRuntime(DummyAuthRuntime):
    def __init__(self, *, scenario: str = "success", leak_prompt: bool = False) -> None:
        super().__init__()
        self._scenario = scenario
        self._leak_prompt = leak_prompt

    def launch(self, launch: RealCodexWorkerLaunch) -> CommandResult:
        launch.preflight_result_path.write_text(
            json.dumps(
                {
                    "docker_available": True,
                    "image_configured": True,
                    "mount_verified": True,
                    "git_in_container": True,
                    "codex_in_container": True,
                    "auth_env_in_container": False,
                    "chatgpt_login_mount_visible": True,
                    "chatgpt_login_mount_writable": True,
                    "chatgpt_login_exec_usable": True,
                    "direct_host_fallback_disabled": True,
                    "blocked_reason": None,
                    "docker_image": launch.request.docker_image,
                    "container_workdir": launch.request.container_worktree_path,
                    "codex_home_path": launch.request.codex_home_path,
                    "probe_command": "probe",
                    "probe_stdout": "",
                    "probe_stderr": "",
                },
                indent=2,
                sort_keys=True,
            )
            + "\n",
            encoding="utf-8",
        )

        if self._scenario == "auth_failure":
            payload = json.loads(launch.preflight_result_path.read_text(encoding="utf-8"))
            payload["blocked_reason"] = (
                "Codex auth is missing inside the Docker container. ChatGPT login mount is writable "
                "but not explicitly allowed. Set CODEX_ALLOW_CHATGPT_LOGIN_MOUNT=1 to permit mounted login-state auth."
            )
            launch.preflight_result_path.write_text(
                json.dumps(payload, indent=2, sort_keys=True) + "\n",
                encoding="utf-8",
            )
            self._record_lifecycle(
                launch.lifecycle_path,
                event="preflight_blocked",
                message="Docker preflight blocked worker launch.",
            )
            raise RuntimeError("blocked")

        if self._scenario == "timeout":
            self._record_lifecycle(
                launch.lifecycle_path,
                event="agent_timeout",
                message="Dockerized Codex worker timed out.",
            )
            raise TimeoutError("Dockerized Codex worker timed out after 1 seconds.")

        self._record_lifecycle(
            launch.lifecycle_path,
            event="agent_started",
            message="Launching Dockerized Codex worker.",
            data={"command": ["docker", "run", "demo"]},
        )

        if self._scenario == "container_failure":
            self._record_lifecycle(
                launch.lifecycle_path,
                event="agent_exited",
                message="Dockerized Codex worker finished.",
                data={"return_code": 125},
            )
            return CommandResult(command="docker run demo", return_code=125, stdout="", stderr="container failed")

        if self._scenario == "codex_failure":
            launch.codex_exit_code_path.write_text("9\n", encoding="utf-8")
            self._record_lifecycle(
                launch.lifecycle_path,
                event="agent_exited",
                message="Dockerized Codex worker finished.",
                data={"return_code": 9},
            )
            return CommandResult(command="docker run demo", return_code=9, stdout="", stderr="codex failed")

        if self._scenario == "missing_artifact":
            launch.codex_exit_code_path.write_text("0\n", encoding="utf-8")
            launch.codex_last_message_path.write_text("OK\n", encoding="utf-8")
            self._record_lifecycle(
                launch.lifecycle_path,
                event="agent_exited",
                message="Dockerized Codex worker finished.",
                data={"return_code": 0},
            )
            return CommandResult(command="docker run demo", return_code=0, stdout='{"type":"item.completed"}\n', stderr="")

        launch.codex_exit_code_path.write_text("0\n", encoding="utf-8")
        launch.codex_last_message_path.write_text("OK\n", encoding="utf-8")
        launch.stdout_log_path.write_text('{"type":"item.completed","item":{"text":"OK"}}\n', encoding="utf-8")
        launch.stderr_log_path.write_text("", encoding="utf-8")
        self._write_success_artifact(launch)

        if self._scenario == "dirty_worktree":
            (launch.request.host_worktree_path / "extra.txt").write_text("dirty\n", encoding="utf-8")

        self._record_lifecycle(
            launch.lifecycle_path,
            event="agent_exited",
            message="Dockerized Codex worker finished.",
            data={"return_code": 0},
        )
        return CommandResult(command="docker run demo", return_code=0, stdout='{"type":"item.completed"}\n', stderr="")

    def cleanup(self, launch: RealCodexWorkerLaunch) -> None:
        if not self._leak_prompt and launch.prompt_file_path.exists():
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
            )
            self._remove_worktree(launch.request)
            self._record_lifecycle(
                launch.lifecycle_path,
                event="worktree_removed",
                message="Removed worker worktree.",
            )

        subprocess.run(
            ["git", "-C", launch.request.repo_path, "branch", "-D", launch.request.worker_branch],
            check=False,
            capture_output=True,
            text=True,
        )
        self._record_lifecycle(
            launch.lifecycle_path,
            event="branch_removed",
            message="Removed worker branch.",
        )

        if launch.host_auth_home_path.exists():
            shutil.rmtree(launch.host_auth_home_path, ignore_errors=True)
            self._record_lifecycle(
                launch.lifecycle_path,
                event="auth_home_removed",
                message="Removed isolated writable CODEX_HOME copy.",
            )

    def _write_success_artifact(self, launch: RealCodexWorkerLaunch) -> None:
        head_sha = subprocess.run(
            ["git", "-C", launch.request.repo_path, "rev-parse", launch.request.worker_branch],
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


class DependencyArtifactRuntime(SimulatedRuntime):
    def _write_success_artifact(self, launch: RealCodexWorkerLaunch) -> None:
        super()._write_success_artifact(launch)
        for artifact_name, contents in dependency_artifact_outputs(launch.request.worker_id).items():
            (launch.worker_root / artifact_name).write_text(contents, encoding="utf-8")


class MainBranchAdvanceRuntime(SimulatedRuntime):
    _advance_lock = threading.Lock()
    _advanced_repos: set[str] = set()

    def __init__(self) -> None:
        super().__init__(scenario="success")

    def launch(self, launch: RealCodexWorkerLaunch) -> CommandResult:
        result = super().launch(launch)
        repo_key = str(launch.request.repo_path.resolve())
        with self._advance_lock:
            if repo_key not in self._advanced_repos:
                self._advanced_repos.add(repo_key)
                target = launch.request.repo_path / "README.md"
                target.write_text(target.read_text(encoding="utf-8") + "advanced\n", encoding="utf-8")
                subprocess.run(["git", "-C", launch.request.repo_path, "add", "README.md"], check=True)
                subprocess.run(
                    ["git", "-C", launch.request.repo_path, "commit", "-m", "advance main during runtime"],
                    check=True,
                    capture_output=True,
                    text=True,
                )
        return result


class CommittingRuntime(SimulatedRuntime):
    def __init__(self, *, commits_per_worker: int = 1) -> None:
        super().__init__(scenario="success")
        self._commits_per_worker = commits_per_worker

    def launch(self, launch: RealCodexWorkerLaunch) -> CommandResult:
        worktree_path = launch.request.host_worktree_path
        git_dir = launch.request.repo_path / ".git" / "worktrees" / launch.request.worker_dirname
        for index in range(self._commits_per_worker):
            target = worktree_path / f"{launch.request.worker_id.lower()}-{index + 1}.txt"
            target.write_text(f"{launch.request.worker_id} commit {index + 1}\n", encoding="utf-8")
            git_command = [
                "git",
                f"--git-dir={git_dir}",
                f"--work-tree={worktree_path}",
            ]
            subprocess.run([*git_command, "add", target.name], check=True)
            subprocess.run(
                [*git_command, "commit", "-m", f"{launch.request.worker_id} commit {index + 1}"],
                check=True,
                capture_output=True,
                text=True,
            )
        return super().launch(launch)


def dependency_artifact_outputs(worker_id: str) -> dict[str, str]:
    return {
        "W01": {
            "base_summary.yaml": "base: W01\n",
        },
        "W02": {
            "analysis_a.yaml": "analysis: A\n",
        },
        "W03": {
            "analysis_b.yaml": "analysis: B\n",
        },
        "W04": {
            "final_summary.yaml": "final: W04\n",
        },
    }.get(worker_id, {})
