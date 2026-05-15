from __future__ import annotations

from dataclasses import asdict, dataclass
import json
from pathlib import Path
from typing import Any, Callable

from ..commands import run_command
from .artifact_bus import ArtifactBus, ArtifactBusError
from .real_worker import RealCodexWorkerRequest
from .result_validation import RealCodexWorkerValidationRunner, RuntimeFailureCode
from .supervisor_digest_gate import SupervisorDigestGateGenerator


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
    blocking_failures: list[dict[str, str]]
    final_gate_path: Path
    supervisor_result_path: Path


WorkerRunnerFactory = Callable[[SupervisorWorkerSpec], RealCodexWorkerValidationRunner]


class MultiWorkerSupervisorRunner:
    def __init__(
        self,
        *,
        worker_runner_factory: WorkerRunnerFactory | None = None,
        reactor_digest_generator: Any | None = None,
        final_gate_generator: SupervisorDigestGateGenerator | None = None,
    ) -> None:
        self._worker_runner_factory = worker_runner_factory or (lambda _spec: RealCodexWorkerValidationRunner())
        if reactor_digest_generator is None:
            from ..reactor import ReactorDigestGenerator

            self._reactor_digest_generator = ReactorDigestGenerator()
        else:
            self._reactor_digest_generator = reactor_digest_generator
        self._final_gate_generator = final_gate_generator or SupervisorDigestGateGenerator()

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
        reactor_digest_path = self._reactor_digest_generator.generate(run_id=request.run_id, artifact_root=artifact_root)
        final_gate = self._final_gate_generator.generate(
            run_id=request.run_id,
            repo_path=request.repo_path,
            artifact_root=artifact_root,
            final_gate_path=request.final_gate_path,
            cleanup=cleanup,
        )
        passed = bool(final_gate["passed"])
        success_count = int(final_gate["success_count"])
        failure_count = int(final_gate["failure_count"])
        status = "success" if passed else "failure"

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
            blocking_failures=list(final_gate["blocking_failures"]),
            final_gate_path=request.final_gate_path,
            supervisor_result_path=supervisor_result_path,
        )
        supervisor_result_path.write_text(
            json.dumps(self._to_jsonable(result), indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )
        return result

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

    def _artifact_bus_error_code(self, error: ArtifactBusError) -> str:
        if error.code == "ARTIFACT_MISSING":
            return RuntimeFailureCode.ARTIFACT_MISSING.value
        return RuntimeFailureCode.ARTIFACT_INVALID.value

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
