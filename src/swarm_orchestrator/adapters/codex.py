from __future__ import annotations

from pathlib import Path
import json

from ..commands import run_command
from ..models import LaunchArtifacts, WorkerRuntimeContext, WorkerTask
from .base import WorkerAdapter
from .docker_preflight import DockerCodexRuntimePreflight


class CodexWorkerAdapter(WorkerAdapter):
    """
    Configuration-driven Codex adapter.

    Dry-runs work without a command template. Real launches require an explicit
    template that matches the local Codex CLI shape, for example:

        ["codex", "exec", "--cwd", "{worktree_path}", "--task-file", "{task_file}"]
    """

    def __init__(self, command_template: tuple[str, ...] | None = None) -> None:
        self._command_template = command_template
        self._docker_preflight = DockerCodexRuntimePreflight()

    @property
    def adapter_id(self) -> str:
        return "codex"

    def prepare_launch(
        self,
        task: WorkerTask,
        context: WorkerRuntimeContext,
    ) -> LaunchArtifacts:
        context.worker_root.mkdir(parents=True, exist_ok=True)
        task_file = context.worker_root / "worker-task.json"
        transcript_file = context.worker_root / "codex-transcript.txt"

        payload = {
            "schema_version": "swarm.worker-task.v1",
            "worker_id": task.task_id,
            "title": task.title,
            "prompt": task.prompt,
            "target_paths": list(task.target_paths),
            "validation_commands": list(task.validation_commands),
            "depends_on": list(task.depends_on),
            "metadata": task.metadata,
            "worktree_path": str(context.worktree_path),
        }
        task_file.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        transcript_file.touch()

        command = self._render_command(task, context, task_file, transcript_file)
        return LaunchArtifacts(task_file=task_file, transcript_file=transcript_file, command=command)

    def launch(
        self,
        task: WorkerTask,
        context: WorkerRuntimeContext,
        artifacts: LaunchArtifacts,
    ) -> LaunchArtifacts:
        if context.dry_run:
            return artifacts

        if self._command_template is None:
            raise RuntimeError(
                "CodexWorkerAdapter requires a command_template for non-dry-run execution."
            )

        preflight_result = self._docker_preflight.verify(artifacts.command)
        if preflight_result.blocked:
            raise RuntimeError(
                "Docker Codex runtime preflight BLOCKED: "
                + str(preflight_result.blocked_reason)
            )

        command_result = run_command(artifacts.command, cwd=context.worktree_path)
        artifacts.return_code = command_result.return_code
        artifacts.stdout = command_result.stdout
        artifacts.stderr = command_result.stderr
        if artifacts.stdout:
            artifacts.transcript_file.write_text(artifacts.stdout, encoding="utf-8")
        return artifacts

    def _render_command(
        self,
        task: WorkerTask,
        context: WorkerRuntimeContext,
        task_file: Path,
        transcript_file: Path,
    ) -> tuple[str, ...]:
        template = self._command_template or (
            "codex",
            "<configure-command-template>",
            "{task_file}",
        )
        substitutions = {
            "worker_id": task.task_id,
            "worktree_path": str(context.worktree_path),
            "task_file": str(task_file),
            "transcript_file": str(transcript_file),
            "prompt": task.prompt,
        }
        return tuple(part.format(**substitutions) for part in template)
