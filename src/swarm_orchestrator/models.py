from __future__ import annotations

from dataclasses import asdict, dataclass, field, is_dataclass
from enum import StrEnum
from pathlib import Path
import re
from typing import Any


TASK_ID_PATTERN = re.compile(r"^[a-z0-9][a-z0-9._-]*$")


class WorkerState(StrEnum):
    CREATED = "created"
    REPO_VALIDATED = "repo_validated"
    WORKTREE_PREPARED = "worktree_prepared"
    QUEUED = "queued"
    RUNNING = "running"
    AWAITING_VALIDATION = "awaiting_validation"
    VALIDATION_FAILED = "validation_failed"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


class WorkerEvent(StrEnum):
    REPO_VALIDATED = "repo_validated"
    PREPARE_WORKTREE = "prepare_worktree"
    QUEUE = "queue"
    START = "start"
    REQUEST_VALIDATION = "request_validation"
    VALIDATION_PASSED = "validation_passed"
    VALIDATION_FAILED = "validation_failed"
    FAIL = "fail"
    CANCEL = "cancel"


@dataclass(slots=True)
class WorkerTask:
    task_id: str
    title: str
    prompt: str
    target_paths: tuple[str, ...] = ()
    validation_commands: tuple[str, ...] = ()
    depends_on: tuple[str, ...] = ()
    adapter: str = "codex"
    metadata: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not TASK_ID_PATTERN.fullmatch(self.task_id):
            raise ValueError(
                f"Invalid worker task id '{self.task_id}'. "
                "Use lowercase letters, numbers, dots, underscores, or hyphens."
            )
        if not self.prompt.strip():
            raise ValueError(f"Worker '{self.task_id}' requires a non-empty prompt.")
        for path in self.target_paths:
            path_obj = Path(path)
            if path_obj.is_absolute() or ".." in path_obj.parts:
                raise ValueError(
                    f"Worker '{self.task_id}' target path '{path}' must stay within the repo."
                )


@dataclass(slots=True)
class OrchestrationSpec:
    run_id: str
    repo_path: Path
    base_branch: str
    workers: tuple[WorkerTask, ...]
    dry_run: bool = False
    max_parallel_workers: int = 1
    output_root: Path = Path(".swarm-runs")
    allow_dirty_repo: bool = False
    skip_repo_checks: bool = False

    def __post_init__(self) -> None:
        if not TASK_ID_PATTERN.fullmatch(self.run_id):
            raise ValueError(
                "run_id must use lowercase letters, numbers, dots, underscores, or hyphens."
            )
        if not self.base_branch.strip():
            raise ValueError("base_branch is required.")
        if self.max_parallel_workers < 1:
            raise ValueError("max_parallel_workers must be at least 1.")
        if not self.workers:
            raise ValueError("At least one worker is required.")

    @property
    def run_root(self) -> Path:
        return self.output_root / self.run_id

    def worker_map(self) -> dict[str, WorkerTask]:
        mapping = {worker.task_id: worker for worker in self.workers}
        if len(mapping) != len(self.workers):
            raise ValueError("Worker task ids must be unique.")
        return mapping


@dataclass(slots=True)
class WorktreePlan:
    worker_id: str
    worktree_path: Path
    branch_name: str
    create_commands: tuple[str, ...]
    cleanup_commands: tuple[str, ...]
    created: bool = False


@dataclass(slots=True)
class WorkerRuntimeContext:
    run_root: Path
    worker_root: Path
    worktree_path: Path
    dry_run: bool


@dataclass(slots=True)
class LaunchArtifacts:
    task_file: Path
    transcript_file: Path
    command: tuple[str, ...]
    return_code: int | None = None
    stdout: str = ""
    stderr: str = ""


@dataclass(slots=True)
class ValidationCommandResult:
    command: str
    return_code: int
    stdout: str
    stderr: str
    skipped: bool = False


@dataclass(slots=True)
class ValidationResult:
    passed: bool
    command_results: tuple[ValidationCommandResult, ...]


@dataclass(slots=True)
class ValidationFeedback:
    worker_id: str
    passed: bool
    summary: str
    feedback_file: Path


@dataclass(slots=True)
class WorkerRecord:
    task: WorkerTask
    state: WorkerState = WorkerState.CREATED
    worktree_plan: WorktreePlan | None = None
    launch_artifacts: LaunchArtifacts | None = None
    validation_result: ValidationResult | None = None
    validation_feedback: ValidationFeedback | None = None
    cleanup_performed: bool = False
    error: str | None = None


@dataclass(slots=True)
class EventRecord:
    timestamp: str
    run_id: str
    worker_id: str | None
    state: str
    event: str
    message: str
    data: dict[str, Any] = field(default_factory=dict)


@dataclass(slots=True)
class OrchestrationResult:
    spec: OrchestrationSpec
    workers: dict[str, WorkerRecord]
    event_log_path: Path
    manifest_path: Path

    @property
    def succeeded(self) -> bool:
        return all(record.state == WorkerState.COMPLETED for record in self.workers.values())


def to_jsonable(value: Any) -> Any:
    if isinstance(value, Path):
        return str(value)
    if isinstance(value, StrEnum):
        return value.value
    if is_dataclass(value):
        return {key: to_jsonable(item) for key, item in asdict(value).items()}
    if isinstance(value, dict):
        return {str(key): to_jsonable(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [to_jsonable(item) for item in value]
    return value
