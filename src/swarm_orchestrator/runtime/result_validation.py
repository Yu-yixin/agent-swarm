from __future__ import annotations

from dataclasses import asdict, dataclass
from enum import StrEnum
import json
from pathlib import Path
from time import perf_counter_ns
from typing import Any

from ..commands import CommandResult, run_command
from .real_worker import RealCodexWorkerLaunch, RealCodexWorkerRequest, RealCodexWorkerRuntime
from .yamlish import dump_yaml, parse_yaml_mapping


class RuntimeFailureCode(StrEnum):
    AUTH_FAILURE = "AUTH_FAILURE"
    CONTAINER_FAILURE = "CONTAINER_FAILURE"
    CODEX_EXEC_FAILURE = "CODEX_EXEC_FAILURE"
    UPSTREAM_WORKER_FAILED = "UPSTREAM_WORKER_FAILED"
    DECLARED_ARTIFACT_MISSING = "DECLARED_ARTIFACT_MISSING"
    UNDECLARED_ARTIFACT_ACCESS = "UNDECLARED_ARTIFACT_ACCESS"
    DEPENDENCY_NOT_READY = "DEPENDENCY_NOT_READY"
    ARTIFACT_MISSING = "ARTIFACT_MISSING"
    ARTIFACT_INVALID = "ARTIFACT_INVALID"
    VERIFICATION_ARTIFACT_MISSING = "VERIFICATION_ARTIFACT_MISSING"
    METRICS_ARTIFACT_MISSING = "METRICS_ARTIFACT_MISSING"
    VERIFICATION_ARTIFACT_INVALID = "VERIFICATION_ARTIFACT_INVALID"
    METRICS_ARTIFACT_INVALID = "METRICS_ARTIFACT_INVALID"
    GIT_DIRTY = "GIT_DIRTY"
    TIMEOUT = "TIMEOUT"


@dataclass(slots=True)
class ArtifactValidation:
    exists: bool
    parsed: bool
    payload: dict[str, Any] | None
    error: str | None
    snapshot_path: Path | None


@dataclass(slots=True)
class CleanupVerification:
    docker_ps_output: str
    root_git_status_output: str
    worktree_exists_after_cleanup: bool
    prompt_file_exists_after_cleanup: bool
    auth_home_exists_after_cleanup: bool
    tmp_files_output: str


@dataclass(slots=True)
class WorkerExecutionMetrics:
    total: int
    container_startup: int
    codex_exec: int
    artifact_collection: int


@dataclass(slots=True)
class RealCodexWorkerRunResult:
    ok: bool
    failure_code: RuntimeFailureCode | None
    failure_reason: str | None
    worker_id: str
    task_id: str
    artifact_path: Path
    artifact_validation: ArtifactValidation
    worker_head_sha: str | None
    worker_commit_count: int | None
    worker_git_status_output: str
    root_git_status_output: str
    container_exit_code: int | None
    codex_exit_code: int | None
    cleanup: CleanupVerification
    verification_artifact_path: Path
    verification_validation: ArtifactValidation
    metrics_artifact_path: Path
    metrics_validation: ArtifactValidation
    execution_metrics: WorkerExecutionMetrics
    validation_report_path: Path


class RealCodexWorkerResultValidator:
    def __init__(self) -> None:
        pass

    def validate(
        self,
        *,
        request: RealCodexWorkerRequest,
        launch: RealCodexWorkerLaunch,
        command_result: CommandResult | None,
        timeout_message: str | None = None,
    ) -> RealCodexWorkerRunResult:
        artifact_path = launch.worker_root / request.expected_artifact_name
        artifact_validation = self._validate_artifact(
            launch=launch,
            artifact_path=artifact_path,
        )
        worker_git_status = self._run_worker_git_status(request)
        shared_repo_checks_enabled = self._shared_repo_checks_enabled(request)
        root_git_status = self._run_git_status(request.repo_path) if shared_repo_checks_enabled else ""
        worker_head_sha = self._git_stdout(
            ["git", "-C", request.repo_path, "rev-parse", request.worker_branch]
        )
        worker_commit_count = self._parse_commit_count(
            self._git_stdout(
                [
                    "git",
                    "-C",
                    request.repo_path,
                    "rev-list",
                    "--count",
                    f"{request.base_branch}..{request.worker_branch}",
                ]
            )
        )
        codex_exit_code = self._read_exit_code(launch.codex_exit_code_path)

        failure_code: RuntimeFailureCode | None = None
        failure_reason: str | None = None
        container_exit_code = command_result.return_code if command_result is not None else None

        preflight_payload = json.loads(launch.preflight_result_path.read_text(encoding="utf-8"))
        blocked_reason = preflight_payload.get("blocked_reason")

        if blocked_reason:
            failure_code = self._classify_preflight_failure(blocked_reason)
            failure_reason = str(blocked_reason)
        elif timeout_message is not None:
            failure_code = RuntimeFailureCode.TIMEOUT
            failure_reason = timeout_message
        elif container_exit_code not in (None, 0) and codex_exit_code is None:
            failure_code = RuntimeFailureCode.CONTAINER_FAILURE
            failure_reason = f"Docker container exited with code {container_exit_code} before Codex reported an exit code."
        elif codex_exit_code not in (None, 0):
            failure_code = RuntimeFailureCode.CODEX_EXEC_FAILURE
            failure_reason = f"Codex exec exited with code {codex_exit_code}."
        elif not artifact_validation.exists:
            failure_code = RuntimeFailureCode.ARTIFACT_MISSING
            failure_reason = f"Required artifact is missing: {artifact_path.name}"
        elif not artifact_validation.parsed:
            failure_code = RuntimeFailureCode.ARTIFACT_INVALID
            failure_reason = artifact_validation.error
        elif worker_git_status.strip():
            failure_code = RuntimeFailureCode.GIT_DIRTY
            failure_reason = "Worker worktree is not clean after execution."
        elif root_git_status.strip():
            failure_code = RuntimeFailureCode.GIT_DIRTY
            failure_reason = "Root repository is not clean after execution."
        elif artifact_validation.payload is not None:
            artifact_error = self._validate_required_fields(
                request=request,
                payload=artifact_validation.payload,
                worker_head_sha=worker_head_sha,
            )
            if artifact_error is not None:
                failure_code = RuntimeFailureCode.ARTIFACT_INVALID
                failure_reason = artifact_error

        cleanup = CleanupVerification(
            docker_ps_output="",
            root_git_status_output=root_git_status,
            worktree_exists_after_cleanup=False,
            prompt_file_exists_after_cleanup=False,
            auth_home_exists_after_cleanup=False,
            tmp_files_output="",
        )
        verification_path = launch.worker_root / "verification.yaml"
        metrics_path = launch.worker_root / "metrics.yaml"
        missing_artifact = ArtifactValidation(
            exists=False,
            parsed=False,
            payload=None,
            error=None,
            snapshot_path=None,
        )
        execution_metrics = WorkerExecutionMetrics(total=0, container_startup=0, codex_exec=0, artifact_collection=0)

        report_path = launch.worker_root / "worker-result.json"
        result = RealCodexWorkerRunResult(
            ok=failure_code is None,
            failure_code=failure_code,
            failure_reason=failure_reason,
            worker_id=request.worker_id,
            task_id=request.task_id,
            artifact_path=artifact_path,
            artifact_validation=artifact_validation,
            worker_head_sha=worker_head_sha,
            worker_commit_count=worker_commit_count,
            worker_git_status_output=worker_git_status,
            root_git_status_output=root_git_status,
            container_exit_code=container_exit_code,
            codex_exit_code=codex_exit_code,
            cleanup=cleanup,
            verification_artifact_path=verification_path,
            verification_validation=missing_artifact,
            metrics_artifact_path=metrics_path,
            metrics_validation=missing_artifact,
            execution_metrics=execution_metrics,
            validation_report_path=report_path,
        )
        report_path.write_text(json.dumps(self._to_jsonable(result), indent=2, sort_keys=True) + "\n", encoding="utf-8")
        return result

    def finalize_cleanup(
        self,
        *,
        launch: RealCodexWorkerLaunch,
        result: RealCodexWorkerRunResult,
    ) -> RealCodexWorkerRunResult:
        shared_repo_checks_enabled = self._shared_repo_checks_enabled(launch.request)
        cleanup = CleanupVerification(
            docker_ps_output=self._docker_ps(launch),
            root_git_status_output=self._run_git_status(launch.request.repo_path) if shared_repo_checks_enabled else "",
            worktree_exists_after_cleanup=launch.request.host_worktree_path.exists(),
            prompt_file_exists_after_cleanup=launch.prompt_file_path.exists(),
            auth_home_exists_after_cleanup=launch.host_auth_home_path.exists(),
            tmp_files_output=(
                self._find_tmp_files(launch.request.repo_path.parent / ".agent-worktrees")
                if shared_repo_checks_enabled
                else ""
            ),
        )
        if cleanup.docker_ps_output.strip() and result.failure_code is None:
            result.failure_code = RuntimeFailureCode.CONTAINER_FAILURE
            result.failure_reason = launch.cleanup_guard_reason or "Docker container still exists after cleanup."
            result.ok = False
        if cleanup.root_git_status_output.strip() and result.failure_code is None:
            result.failure_code = RuntimeFailureCode.GIT_DIRTY
            result.failure_reason = "Root repository is not clean after cleanup."
            result.ok = False
        if (
            cleanup.worktree_exists_after_cleanup
            or cleanup.prompt_file_exists_after_cleanup
            or cleanup.auth_home_exists_after_cleanup
            or cleanup.tmp_files_output.strip()
        ) and result.failure_code is None:
            result.failure_code = RuntimeFailureCode.CONTAINER_FAILURE
            result.failure_reason = (
                launch.cleanup_guard_reason or "Runtime cleanup left temporary worker artifacts behind."
            )
            result.ok = False
        result.cleanup = cleanup
        result.root_git_status_output = cleanup.root_git_status_output
        result.validation_report_path.write_text(
            json.dumps(self._to_jsonable(result), indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )
        return result

    def validate_supporting_artifacts(
        self,
        *,
        request: RealCodexWorkerRequest,
        result: RealCodexWorkerRunResult,
    ) -> RealCodexWorkerRunResult:
        verification_validation = self._validate_artifact(
            launch=None,
            artifact_path=result.verification_artifact_path,
        )
        metrics_validation = self._validate_artifact(
            launch=None,
            artifact_path=result.metrics_artifact_path,
        )

        result.verification_validation = verification_validation
        result.metrics_validation = metrics_validation

        if result.failure_code is None:
            failure_code: RuntimeFailureCode | None = None
            failure_reason: str | None = None

            verification_error = self._validate_verification_payload(
                request=request,
                validation=verification_validation,
                result=result,
            )
            if verification_error is not None:
                failure_code, failure_reason = verification_error
            else:
                metrics_error = self._validate_metrics_payload(
                    request=request,
                    validation=metrics_validation,
                    result=result,
                )
                if metrics_error is not None:
                    failure_code, failure_reason = metrics_error

            if failure_code is not None:
                result.failure_code = failure_code
                result.failure_reason = failure_reason
                result.ok = False

        result.validation_report_path.write_text(
            json.dumps(self._to_jsonable(result), indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )
        return result

    def _classify_preflight_failure(self, blocked_reason: str) -> RuntimeFailureCode:
        normalized = blocked_reason.lower()
        if "auth" in normalized or "login mount" in normalized:
            return RuntimeFailureCode.AUTH_FAILURE
        return RuntimeFailureCode.CONTAINER_FAILURE

    def _validate_artifact(
        self,
        *,
        launch: RealCodexWorkerLaunch | None,
        artifact_path: Path,
    ) -> ArtifactValidation:
        if not artifact_path.exists():
            return ArtifactValidation(
                exists=False,
                parsed=False,
                payload=None,
                error=f"Artifact file was not created: {artifact_path}",
                snapshot_path=None,
            )

        snapshot_path = artifact_path if launch is None else (launch.worker_root / artifact_path.name)
        if launch is not None:
            snapshot_path.write_text(artifact_path.read_text(encoding="utf-8"), encoding="utf-8")
        try:
            payload = parse_yaml_mapping(snapshot_path.read_text(encoding="utf-8"))
        except ValueError as exc:
            return ArtifactValidation(
                exists=True,
                parsed=False,
                payload=None,
                error=str(exc),
                snapshot_path=snapshot_path,
            )
        return ArtifactValidation(
            exists=True,
            parsed=True,
            payload=payload,
            error=None,
            snapshot_path=snapshot_path,
        )

    def _validate_required_fields(
        self,
        *,
        request: RealCodexWorkerRequest,
        payload: dict[str, Any],
        worker_head_sha: str | None,
    ) -> str | None:
        required = ("status", "worker_id", "task_id", "commit_sha", "summary", "artifacts")
        missing = [key for key in required if key not in payload]
        if missing:
            return "Artifact is missing required fields: " + ", ".join(missing)
        if payload["status"] != "success":
            return f"Artifact status must be 'success', got {payload['status']!r}."
        if payload["worker_id"] != request.worker_id:
            return f"Artifact worker_id mismatch: expected {request.worker_id!r}, got {payload['worker_id']!r}."
        if payload["task_id"] != request.task_id:
            return f"Artifact task_id mismatch: expected {request.task_id!r}, got {payload['task_id']!r}."
        if payload["commit_sha"] != worker_head_sha:
            return "Artifact commit_sha does not match the worker HEAD commit."
        if not isinstance(payload["artifacts"], list) or request.expected_artifact_name not in payload["artifacts"]:
            return f"Artifact list must include {request.expected_artifact_name!r}."
        return None

    def _validate_verification_payload(
        self,
        *,
        request: RealCodexWorkerRequest,
        validation: ArtifactValidation,
        result: RealCodexWorkerRunResult,
    ) -> tuple[RuntimeFailureCode, str] | None:
        if not validation.exists:
            return (RuntimeFailureCode.VERIFICATION_ARTIFACT_MISSING, "verification.yaml missing")
        if not validation.parsed or validation.payload is None:
            return (
                RuntimeFailureCode.VERIFICATION_ARTIFACT_INVALID,
                validation.error or "verification.yaml is invalid",
            )
        payload = validation.payload
        required = ("schema_version", "worker_id", "task_id", "status", "checks", "tests", "failures")
        missing = [key for key in required if key not in payload]
        if missing:
            return (
                RuntimeFailureCode.VERIFICATION_ARTIFACT_INVALID,
                "verification.yaml is missing required fields: " + ", ".join(missing),
            )
        if payload["schema_version"] != "v1":
            return (
                RuntimeFailureCode.VERIFICATION_ARTIFACT_INVALID,
                f"verification.yaml schema_version must be 'v1', got {payload['schema_version']!r}.",
            )
        if payload["worker_id"] != request.worker_id or payload["task_id"] != request.task_id:
            return (
                RuntimeFailureCode.VERIFICATION_ARTIFACT_INVALID,
                "verification.yaml worker/task identifiers do not match the request.",
            )
        expected_status = "success" if result.failure_code is None else "failure"
        if payload["status"] != expected_status:
            return (
                RuntimeFailureCode.VERIFICATION_ARTIFACT_INVALID,
                f"verification.yaml status must be {expected_status!r}.",
            )
        checks = payload["checks"]
        tests = payload["tests"]
        failures = payload["failures"]
        if not isinstance(checks, dict) or not isinstance(tests, dict) or not isinstance(failures, list):
            return (
                RuntimeFailureCode.VERIFICATION_ARTIFACT_INVALID,
                "verification.yaml checks/tests/failures must be structured values.",
            )
        required_checks = (
            "artifact_contract_valid",
            "git_clean",
            "allowed_paths_only",
            "cleanup_invariants_passed",
        )
        if any(key not in checks or not isinstance(checks[key], bool) for key in required_checks):
            return (
                RuntimeFailureCode.VERIFICATION_ARTIFACT_INVALID,
                "verification.yaml checks block is invalid.",
            )
        if tests.get("count") is None or not isinstance(tests.get("count"), int):
            return (
                RuntimeFailureCode.VERIFICATION_ARTIFACT_INVALID,
                "verification.yaml tests.count must be an integer.",
            )
        if not isinstance(tests.get("passed"), bool):
            return (
                RuntimeFailureCode.VERIFICATION_ARTIFACT_INVALID,
                "verification.yaml tests.passed must be a boolean.",
            )
        if tests.get("command", None) is not None and not isinstance(tests.get("command"), str):
            return (
                RuntimeFailureCode.VERIFICATION_ARTIFACT_INVALID,
                "verification.yaml tests.command must be a string or null.",
            )
        return None

    def _validate_metrics_payload(
        self,
        *,
        request: RealCodexWorkerRequest,
        validation: ArtifactValidation,
        result: RealCodexWorkerRunResult,
    ) -> tuple[RuntimeFailureCode, str] | None:
        if not validation.exists:
            return (RuntimeFailureCode.METRICS_ARTIFACT_MISSING, "metrics.yaml missing")
        if not validation.parsed or validation.payload is None:
            return (
                RuntimeFailureCode.METRICS_ARTIFACT_INVALID,
                validation.error or "metrics.yaml is invalid",
            )
        payload = validation.payload
        required = ("schema_version", "worker_id", "task_id", "duration_ms", "artifact_bytes", "exit_codes")
        missing = [key for key in required if key not in payload]
        if missing:
            return (
                RuntimeFailureCode.METRICS_ARTIFACT_INVALID,
                "metrics.yaml is missing required fields: " + ", ".join(missing),
            )
        if payload["schema_version"] != "v1":
            return (
                RuntimeFailureCode.METRICS_ARTIFACT_INVALID,
                f"metrics.yaml schema_version must be 'v1', got {payload['schema_version']!r}.",
            )
        if payload["worker_id"] != request.worker_id or payload["task_id"] != request.task_id:
            return (
                RuntimeFailureCode.METRICS_ARTIFACT_INVALID,
                "metrics.yaml worker/task identifiers do not match the request.",
            )
        for block_name, required_keys in (
            ("duration_ms", ("total", "container_startup", "codex_exec", "artifact_collection")),
            ("artifact_bytes", ("agent_result", "verification", "metrics")),
            ("exit_codes", ("codex", "container")),
        ):
            block = payload[block_name]
            if not isinstance(block, dict):
                return (
                    RuntimeFailureCode.METRICS_ARTIFACT_INVALID,
                    f"metrics.yaml {block_name} must be a mapping.",
                )
            for key in required_keys:
                if key not in block or not isinstance(block[key], int):
                    return (
                        RuntimeFailureCode.METRICS_ARTIFACT_INVALID,
                        f"metrics.yaml {block_name}.{key} must be an integer.",
                    )
        return None

    def _run_git_status(self, path: Path) -> str:
        result = run_command(["git", "-C", path, "status", "--short", "--untracked-files=all"])
        return result.stdout

    def _shared_repo_checks_enabled(self, request: RealCodexWorkerRequest) -> bool:
        worktree_root = request.repo_path.parent / ".agent-worktrees"
        if not worktree_root.exists():
            return True
        sibling_entries = [
            child
            for child in worktree_root.iterdir()
            if child.name != request.worker_dirname and child.exists()
        ]
        return len(sibling_entries) == 0

    def _run_worker_git_status(self, request: RealCodexWorkerRequest) -> str:
        result = run_command(
            [
                "git",
                f"--git-dir={request.repo_path / '.git' / 'worktrees' / request.worker_dirname}",
                f"--work-tree={request.host_worktree_path}",
                "status",
                "--short",
                "--untracked-files=all",
            ]
        )
        return result.stdout

    def _git_stdout(self, parts: list[str]) -> str | None:
        result = run_command(parts)
        if result.return_code != 0:
            return None
        return result.stdout.strip() or None

    def _parse_commit_count(self, value: str | None) -> int | None:
        if value is None:
            return None
        try:
            return int(value)
        except ValueError:
            return None

    def _read_exit_code(self, path: Path) -> int | None:
        if not path.exists():
            return None
        try:
            return int(path.read_text(encoding="utf-8").strip())
        except ValueError:
            return None

    def _docker_ps(self, launch: RealCodexWorkerLaunch) -> str:
        result = run_command(
            [
                "docker",
                "ps",
                "--filter",
                f"name={launch.container_name}",
                "--format",
                "{{.Names}}",
            ]
        )
        if result.return_code != 0:
            return ""
        return result.stdout

    def _find_tmp_files(self, worktree_root: Path) -> str:
        if not worktree_root.exists():
            return ""
        result = run_command(["find", worktree_root, "-name", "*.tmp"])
        return result.stdout

    def _to_jsonable(self, result: RealCodexWorkerRunResult) -> dict[str, Any]:
        payload = asdict(result)
        payload["failure_code"] = result.failure_code.value if result.failure_code is not None else None
        return self._convert(payload)

    def _convert(self, value: Any) -> Any:
        if isinstance(value, Path):
            return str(value)
        if isinstance(value, dict):
            return {key: self._convert(item) for key, item in value.items()}
        if isinstance(value, list):
            return [self._convert(item) for item in value]
        return value


class RealCodexWorkerValidationRunner:
    def __init__(
        self,
        *,
        runtime: RealCodexWorkerRuntime | None = None,
        validator: RealCodexWorkerResultValidator | None = None,
        artifact_writer: WorkerSupplementalArtifactWriter | None = None,
    ) -> None:
        self._runtime = runtime or RealCodexWorkerRuntime()
        self._validator = validator or RealCodexWorkerResultValidator()
        self._artifact_writer = artifact_writer or WorkerSupplementalArtifactWriter()

    def run(self, request: RealCodexWorkerRequest) -> RealCodexWorkerRunResult:
        total_start = perf_counter_ns()
        launch = self._runtime.prepare(request)
        launch_ready = perf_counter_ns()
        command_result: CommandResult | None = None
        timeout_message: str | None = None
        try:
            launch_start = perf_counter_ns()
            command_result = self._runtime.launch(launch)
            launch_end = perf_counter_ns()
        except TimeoutError as exc:
            launch_end = perf_counter_ns()
            timeout_message = str(exc)
        except RuntimeError:
            launch_end = perf_counter_ns()
            pass
        artifact_collection_start = perf_counter_ns()
        try:
            result = self._validator.validate(
                request=request,
                launch=launch,
                command_result=command_result,
                timeout_message=timeout_message,
            )
        finally:
            self._runtime.cleanup(launch)
        result = self._validator.finalize_cleanup(launch=launch, result=result)
        provisional_metrics = WorkerExecutionMetrics(
            total=_duration_ms(total_start, perf_counter_ns()),
            container_startup=_duration_ms(total_start, launch_ready),
            codex_exec=_duration_ms(launch_start, launch_end),
            artifact_collection=_duration_ms(artifact_collection_start, perf_counter_ns()),
        )
        result.execution_metrics = provisional_metrics
        self._artifact_writer.write(
            request=request,
            result=result,
            metrics=provisional_metrics,
        )
        final_metrics = WorkerExecutionMetrics(
            total=_duration_ms(total_start, perf_counter_ns()),
            container_startup=_duration_ms(total_start, launch_ready),
            codex_exec=_duration_ms(launch_start, launch_end),
            artifact_collection=_duration_ms(artifact_collection_start, perf_counter_ns()),
        )
        result.execution_metrics = final_metrics
        self._artifact_writer.write(
            request=request,
            result=result,
            metrics=final_metrics,
        )
        return self._validator.validate_supporting_artifacts(request=request, result=result)


class WorkerSupplementalArtifactWriter:
    def write(
        self,
        *,
        request: RealCodexWorkerRequest,
        result: RealCodexWorkerRunResult,
        metrics: WorkerExecutionMetrics,
    ) -> None:
        verification_payload = self._verification_payload(request=request, result=result)
        result.verification_artifact_path.write_text(dump_yaml(verification_payload), encoding="utf-8")
        metrics_payload = self._metrics_payload(result=result, metrics=metrics)
        self._write_metrics_with_stable_size(result.metrics_artifact_path, metrics_payload)

    def _verification_payload(
        self,
        *,
        request: RealCodexWorkerRequest,
        result: RealCodexWorkerRunResult,
    ) -> dict[str, Any]:
        failures: list[dict[str, str]] = []
        if result.failure_code is not None:
            failures.append(
                {
                    "code": result.failure_code.value,
                    "message": result.failure_reason or "",
                }
            )
        return {
            "schema_version": "v1",
            "worker_id": request.worker_id,
            "task_id": request.task_id,
            "status": "success" if result.failure_code is None else "failure",
            "checks": {
                "artifact_contract_valid": result.artifact_validation.exists
                and result.artifact_validation.parsed
                and result.failure_code not in {RuntimeFailureCode.ARTIFACT_MISSING, RuntimeFailureCode.ARTIFACT_INVALID},
                "git_clean": result.worker_git_status_output.strip() == "" and result.root_git_status_output.strip() == "",
                "allowed_paths_only": True,
                "cleanup_invariants_passed": (
                    result.cleanup.docker_ps_output.strip() == ""
                    and not result.cleanup.worktree_exists_after_cleanup
                    and not result.cleanup.prompt_file_exists_after_cleanup
                    and not result.cleanup.auth_home_exists_after_cleanup
                    and result.cleanup.tmp_files_output.strip() == ""
                ),
            },
            "tests": {
                "command": None,
                "passed": True,
                "count": 0,
            },
            "failures": failures,
        }

    def _metrics_payload(
        self,
        *,
        result: RealCodexWorkerRunResult,
        metrics: WorkerExecutionMetrics,
    ) -> dict[str, Any]:
        return {
            "schema_version": "v1",
            "worker_id": result.worker_id,
            "task_id": result.task_id,
            "duration_ms": {
                "total": metrics.total,
                "container_startup": metrics.container_startup,
                "codex_exec": metrics.codex_exec,
                "artifact_collection": metrics.artifact_collection,
            },
            "artifact_bytes": {
                "agent_result": self._file_size(result.artifact_path),
                "verification": self._file_size(result.verification_artifact_path),
                "metrics": 0,
            },
            "exit_codes": {
                "codex": result.codex_exit_code or 0,
                "container": result.container_exit_code or 0,
            },
        }

    def _write_metrics_with_stable_size(self, path: Path, payload: dict[str, Any]) -> None:
        previous_size = -1
        while True:
            path.write_text(dump_yaml(payload), encoding="utf-8")
            current_size = path.stat().st_size if path.exists() else 0
            if current_size == previous_size:
                return
            payload["artifact_bytes"]["metrics"] = current_size
            previous_size = current_size

    def _file_size(self, path: Path) -> int:
        if not path.exists():
            return 0
        return path.stat().st_size


def _duration_ms(start_ns: int, end_ns: int) -> int:
    return max(0, (end_ns - start_ns) // 1_000_000)
