from __future__ import annotations

from dataclasses import asdict, dataclass
import json
from pathlib import Path
from typing import Any, Callable

from ..commands import run_command
from .artifact_bus import ArtifactBus, ArtifactBusError
from .real_worker import RealCodexWorkerRequest
from .result_validation import RealCodexWorkerValidationRunner, RuntimeFailureCode


@dataclass(slots=True)
class SupervisorWorkerSpec:
    worker_id: str
    task_id: str
    branch: str
    prompt: str
    expected_artifact: str = "agent_result.yaml"
    worker_dirname: str | None = None

    def resolved_worker_dirname(self) -> str:
        if self.worker_dirname is not None:
            return self.worker_dirname
        normalized = self.task_id.replace("_", "-").replace("/", "-")
        return f"{self.worker_id.lower()}-{normalized}"


@dataclass(slots=True)
class MultiWorkerSupervisorRequest:
    repo_path: Path
    base_branch: str
    docker_image: str
    output_root: Path
    final_gate_path: Path
    run_id: str
    workers: list[SupervisorWorkerSpec]
    artifact_root: Path | None = None
    required_worker_artifacts: tuple[str, ...] = ("agent_result.yaml", "verification.yaml", "metrics.yaml")
    timeout_seconds: int = 300


@dataclass(slots=True)
class WorkerSummary:
    passed: bool
    status: str
    artifact: str
    artifact_path: Path
    codex_exit_code: int | None
    container_exit_code: int | None
    worker_branch: str
    failure_code: str | None
    failure_reason: str | None
    validation_report_path: Path
    collected_artifacts: dict[str, Path]
    artifact_bus_dir: Path | None


@dataclass(slots=True)
class SupervisorCleanupSummary:
    git_status_clean: bool
    orphan_worktrees: bool
    temp_prompt_files: bool
    git_status_output: str
    orphan_worktree_output: str
    temp_prompt_files_output: str


@dataclass(slots=True)
class MultiWorkerSupervisorResult:
    run_id: str
    status: str
    passed: bool
    worker_count: int
    success_count: int
    failure_count: int
    workers: dict[str, WorkerSummary]
    cleanup: SupervisorCleanupSummary
    artifact_root: Path
    reactor_digest_path: Path
    final_gate_path: Path
    supervisor_result_path: Path


WorkerRunnerFactory = Callable[[SupervisorWorkerSpec], RealCodexWorkerValidationRunner]


class MultiWorkerSupervisorRunner:
    def __init__(
        self,
        *,
        worker_runner_factory: WorkerRunnerFactory | None = None,
        reactor_digest_generator: Any | None = None,
    ) -> None:
        self._worker_runner_factory = worker_runner_factory or (lambda _spec: RealCodexWorkerValidationRunner())
        if reactor_digest_generator is None:
            from ..reactor import ReactorDigestGenerator

            self._reactor_digest_generator = ReactorDigestGenerator()
        else:
            self._reactor_digest_generator = reactor_digest_generator

    def run(self, request: MultiWorkerSupervisorRequest) -> MultiWorkerSupervisorResult:
        request.output_root.mkdir(parents=True, exist_ok=True)
        request.final_gate_path.parent.mkdir(parents=True, exist_ok=True)
        artifact_root = request.artifact_root or (request.repo_path / ".artifacts" / request.run_id)

        workers_root = request.output_root / "workers"
        workers_root.mkdir(parents=True, exist_ok=True)
        artifact_bus = ArtifactBus(repo_path=request.repo_path, root=artifact_root)
        artifact_bus.prepare_layout()
        worker_summaries: dict[str, WorkerSummary] = {}

        for spec in request.workers:
            worker_request = RealCodexWorkerRequest(
                repo_path=request.repo_path,
                base_branch=request.base_branch,
                docker_image=request.docker_image,
                output_root=workers_root,
                prompt=spec.prompt,
                worker_id=spec.worker_id,
                task_id=spec.task_id,
                worker_dirname=spec.resolved_worker_dirname(),
                worker_branch=spec.branch,
                expected_artifact_name=spec.expected_artifact,
                timeout_seconds=request.timeout_seconds,
            )
            worker_result = self._worker_runner_factory(spec).run(worker_request)
            collected_artifacts: dict[str, Path] = {}
            artifact_bus_dir: Path | None = None
            passed = worker_result.ok
            failure_code = worker_result.failure_code.value if worker_result.failure_code is not None else None
            failure_reason = worker_result.failure_reason
            try:
                collected = artifact_bus.collect_worker_artifacts(
                    worker_id=spec.worker_id,
                    worker_root=worker_result.artifact_path.parent,
                    required_files=request.required_worker_artifacts,
                )
                collected_artifacts = collected.files
                artifact_bus_dir = collected.artifact_dir
            except ArtifactBusError as exc:
                passed = False
                if failure_code is None:
                    failure_code = self._artifact_bus_error_code(exc)
                    failure_reason = exc.message
            worker_summaries[spec.worker_id] = WorkerSummary(
                passed=passed,
                status="success" if passed else "failure",
                artifact=spec.expected_artifact,
                artifact_path=worker_result.artifact_path,
                codex_exit_code=worker_result.codex_exit_code,
                container_exit_code=worker_result.container_exit_code,
                worker_branch=spec.branch,
                failure_code=failure_code,
                failure_reason=failure_reason,
                validation_report_path=worker_result.validation_report_path,
                collected_artifacts=collected_artifacts,
                artifact_bus_dir=artifact_bus_dir,
            )

        cleanup = self._verify_cleanup(request.repo_path)
        passed = self._compute_passed(worker_summaries, cleanup)
        success_count = sum(1 for summary in worker_summaries.values() if summary.passed)
        failure_count = len(worker_summaries) - success_count
        status = "success" if passed else "failure"
        reactor_digest_path = self._reactor_digest_generator.generate(run_id=request.run_id, artifact_root=artifact_root)

        supervisor_result_path = request.output_root / "supervisor-result.json"
        result = MultiWorkerSupervisorResult(
            run_id=request.run_id,
            status=status,
            passed=passed,
            worker_count=len(worker_summaries),
            success_count=success_count,
            failure_count=failure_count,
            workers=worker_summaries,
            cleanup=cleanup,
            artifact_root=artifact_root,
            reactor_digest_path=reactor_digest_path,
            final_gate_path=request.final_gate_path,
            supervisor_result_path=supervisor_result_path,
        )
        supervisor_result_path.write_text(
            json.dumps(self._to_jsonable(result), indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )
        request.final_gate_path.write_text(self._render_final_gate(result), encoding="utf-8")
        return result

    def _compute_passed(
        self,
        worker_summaries: dict[str, WorkerSummary],
        cleanup: SupervisorCleanupSummary,
    ) -> bool:
        artifact_paths = [str(summary.artifact_path) for summary in worker_summaries.values()]
        worker_branches = [summary.worker_branch for summary in worker_summaries.values()]
        return (
            all(summary.passed for summary in worker_summaries.values())
            and len(set(artifact_paths)) == len(artifact_paths)
            and len(set(worker_branches)) == len(worker_branches)
            and cleanup.git_status_clean
            and not cleanup.orphan_worktrees
            and not cleanup.temp_prompt_files
        )

    def _verify_cleanup(self, repo_path: Path) -> SupervisorCleanupSummary:
        git_status = run_command(["git", "-C", repo_path, "status", "--short", "--untracked-files=all"])
        worktree_root = repo_path.parent / ".agent-worktrees"
        orphan_dirs = ""
        tmp_files = ""
        if worktree_root.exists():
            orphan_dirs = run_command(["find", worktree_root, "-mindepth", "1", "-maxdepth", "1"]).stdout
            tmp_files = run_command(["find", worktree_root, "-name", "prompt.txt", "-o", "-name", "*.tmp"]).stdout
        return SupervisorCleanupSummary(
            git_status_clean=git_status.stdout == "",
            orphan_worktrees=orphan_dirs.strip() != "",
            temp_prompt_files=tmp_files.strip() != "",
            git_status_output=git_status.stdout,
            orphan_worktree_output=orphan_dirs,
            temp_prompt_files_output=tmp_files,
        )

    def _render_final_gate(self, result: MultiWorkerSupervisorResult) -> str:
        payload = {
            "run_id": result.run_id,
            "status": result.status,
            "passed": result.passed,
            "artifact_root": str(result.artifact_root),
            "reactor_digest_path": str(result.reactor_digest_path),
            "worker_count": result.worker_count,
            "success_count": result.success_count,
            "failure_count": result.failure_count,
            "workers": {
                worker_id: {
                    "passed": summary.passed,
                    "status": summary.status,
                    "artifact": summary.artifact,
                    "artifact_path": str(summary.artifact_path),
                    "codex_exit_code": summary.codex_exit_code,
                    "container_exit_code": summary.container_exit_code,
                    "worker_branch": summary.worker_branch,
                    "failure_code": summary.failure_code,
                    "failure_reason": summary.failure_reason,
                    "artifact_bus_dir": str(summary.artifact_bus_dir) if summary.artifact_bus_dir is not None else None,
                    "collected_artifacts": {
                        name: str(path) for name, path in summary.collected_artifacts.items()
                    },
                }
                for worker_id, summary in result.workers.items()
            },
            "final_gate": {"passed": result.passed},
            "cleanup": {
                "git_status_clean": result.cleanup.git_status_clean,
                "orphan_worktrees": result.cleanup.orphan_worktrees,
                "temp_prompt_files": result.cleanup.temp_prompt_files,
            },
        }
        return self._dump_yaml(payload)

    def _artifact_bus_error_code(self, error: ArtifactBusError) -> str:
        if error.code == "ARTIFACT_MISSING":
            return RuntimeFailureCode.ARTIFACT_MISSING.value
        return RuntimeFailureCode.ARTIFACT_INVALID.value

    def _dump_yaml(self, value: Any, indent: int = 0) -> str:
        if not isinstance(value, dict):
            raise TypeError("Final gate YAML payload must be a mapping.")
        lines: list[str] = []
        for key, item in value.items():
            prefix = " " * indent
            if isinstance(item, dict):
                lines.append(f"{prefix}{key}:")
                lines.append(self._dump_yaml(item, indent + 2).rstrip("\n"))
            elif isinstance(item, list):
                lines.append(f"{prefix}{key}:")
                if not item:
                    lines.append(f"{prefix}  []")
                else:
                    for element in item:
                        lines.append(f"{prefix}  - {self._scalar_yaml(element)}")
            else:
                lines.append(f"{prefix}{key}: {self._scalar_yaml(item)}")
        return "\n".join(lines) + "\n"

    def _scalar_yaml(self, value: Any) -> str:
        if value is None:
            return "null"
        if isinstance(value, bool):
            return "true" if value else "false"
        if isinstance(value, (int, float)):
            return str(value)
        text = str(value)
        if text == "" or any(char in text for char in (":", "#", "\n", "'", '"')):
            return json.dumps(text)
        return text

    def _to_jsonable(self, result: MultiWorkerSupervisorResult) -> dict[str, Any]:
        return self._convert(asdict(result))

    def _convert(self, value: Any) -> Any:
        if isinstance(value, Path):
            return str(value)
        if isinstance(value, dict):
            return {key: self._convert(item) for key, item in value.items()}
        if isinstance(value, list):
            return [self._convert(item) for item in value]
        return value
