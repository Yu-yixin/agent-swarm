from __future__ import annotations

from dataclasses import dataclass
from pathlib import PurePosixPath
import re
from typing import Any


TASK_SPLIT_ID_PATTERN = re.compile(r"^[a-z0-9][a-z0-9._-]*$")


@dataclass(frozen=True, slots=True)
class DeclaredPath:
    path: str
    is_directory: bool = False

    def __post_init__(self) -> None:
        normalized = self.normalized
        if normalized in {"", "."}:
            raise ValueError("Declared path must not be empty.")
        if normalized.startswith("../") or normalized == "..":
            raise ValueError(f"Declared path '{self.path}' must stay within the repo.")

    @classmethod
    def from_raw(cls, value: str) -> DeclaredPath:
        text = value.strip()
        return cls(path=text, is_directory=text.endswith("/"))

    @property
    def normalized(self) -> str:
        candidate = self.path.replace("\\", "/").rstrip("/")
        pure = PurePosixPath(candidate)
        if pure.is_absolute():
            raise ValueError(f"Declared path '{self.path}' must be relative.")
        if ".." in pure.parts:
            raise ValueError(f"Declared path '{self.path}' must stay within the repo.")
        return pure.as_posix()

    def render(self) -> str:
        if self.is_directory:
            return self.normalized + "/"
        return self.normalized

    def contains(self, other: DeclaredPath) -> bool:
        if self.is_directory:
            return other.normalized == self.normalized or other.normalized.startswith(self.normalized + "/")
        return other.normalized == self.normalized


@dataclass(frozen=True, slots=True)
class AcceptanceCheck:
    text: str

    def __post_init__(self) -> None:
        if not self.text.strip():
            raise ValueError("Acceptance check text must not be empty.")

    @classmethod
    def from_raw(cls, value: str) -> AcceptanceCheck:
        if not isinstance(value, str) or not value.strip():
            raise ValueError("Acceptance check text must not be empty.")
        return cls(text=value.strip())


@dataclass(frozen=True, slots=True)
class TaskSplitDependency:
    upstream_id: str
    downstream_id: str

    def __post_init__(self) -> None:
        if not self.upstream_id.strip() or not self.downstream_id.strip():
            raise ValueError("Task split dependency ids must not be empty.")


@dataclass(frozen=True, slots=True)
class TaskSplitInputTask:
    task_id: str
    goal: str
    constraints: tuple[str, ...]
    expected_outputs: tuple[DeclaredPath, ...]
    allowed_paths: tuple[DeclaredPath, ...]

    def __post_init__(self) -> None:
        if not TASK_SPLIT_ID_PATTERN.fullmatch(self.task_id):
            raise ValueError(
                f"Invalid task split id '{self.task_id}'. "
                "Use lowercase letters, numbers, dots, underscores, or hyphens."
            )
        if not self.goal.strip():
            raise ValueError("Task split goal must not be empty.")
        if not self.expected_outputs:
            raise ValueError("Task split input must declare at least one expected output.")
        if not self.allowed_paths:
            raise ValueError("Task split input must declare at least one allowed path.")

    def as_mapping(self) -> dict[str, Any]:
        return {
            "id": self.task_id,
            "goal": self.goal,
            "constraints": [item for item in self.constraints],
            "expected_outputs": [item.render() for item in self.expected_outputs],
            "allowed_paths": [item.render() for item in self.allowed_paths],
        }


@dataclass(frozen=True, slots=True)
class TaskSplitInput:
    task: TaskSplitInputTask

    @classmethod
    def from_mapping(cls, payload: dict[str, Any]) -> TaskSplitInput:
        if "task" not in payload or not isinstance(payload["task"], dict):
            raise ValueError("Task split input must contain a task mapping.")
        task_payload = payload["task"]
        constraints = _read_string_list(task_payload, "constraints")
        expected_outputs = _read_path_list(task_payload, "expected_outputs")
        allowed_paths = _read_path_list(task_payload, "allowed_paths")
        task = TaskSplitInputTask(
            task_id=_read_string(task_payload, "id"),
            goal=_read_string(task_payload, "goal"),
            constraints=tuple(constraints),
            expected_outputs=tuple(expected_outputs),
            allowed_paths=tuple(allowed_paths),
        )
        return cls(task=task)

    def as_mapping(self) -> dict[str, Any]:
        return {"task": self.task.as_mapping()}


@dataclass(frozen=True, slots=True)
class TaskSplitSubtask:
    subtask_id: str
    role: str
    goal: str
    owned_paths: tuple[DeclaredPath, ...]
    read_paths: tuple[DeclaredPath, ...]
    dependencies: tuple[str, ...]
    expected_artifacts: tuple[DeclaredPath, ...]
    acceptance: tuple[AcceptanceCheck, ...]
    parallel_group: str | None = None

    def __post_init__(self) -> None:
        if not TASK_SPLIT_ID_PATTERN.fullmatch(self.subtask_id):
            raise ValueError(
                f"Invalid subtask id '{self.subtask_id}'. "
                "Use lowercase letters, numbers, dots, underscores, or hyphens."
            )
        if not self.role.strip():
            raise ValueError(f"Subtask {self.subtask_id} role must not be empty.")
        if not self.goal.strip():
            raise ValueError(f"Subtask {self.subtask_id} goal must not be empty.")
        if not self.owned_paths:
            raise ValueError(f"Subtask {self.subtask_id} must own at least one path.")
        if not self.expected_artifacts:
            raise ValueError(f"Subtask {self.subtask_id} must declare at least one expected artifact.")

    def as_mapping(self) -> dict[str, Any]:
        return {
            "id": self.subtask_id,
            "role": self.role,
            "goal": self.goal,
            "owned_paths": [item.render() for item in self.owned_paths],
            "read_paths": [item.render() for item in self.read_paths],
            "dependencies": [item for item in self.dependencies],
            **(
                {"parallel_group": self.parallel_group}
                if self.parallel_group is not None
                else {}
            ),
            "expected_artifacts": [item.render() for item in self.expected_artifacts],
            "acceptance": [item.text for item in self.acceptance],
        }

    @classmethod
    def from_mapping(cls, payload: dict[str, Any]) -> TaskSplitSubtask:
        if not isinstance(payload, dict):
            raise ValueError("Task split subtask must be a mapping.")
        return cls(
            subtask_id=_read_string(payload, "id"),
            role=_read_string(payload, "role"),
            goal=_read_string(payload, "goal"),
            owned_paths=tuple(_read_path_list(payload, "owned_paths")),
            read_paths=tuple(_read_path_list(payload, "read_paths")),
            dependencies=tuple(_read_string_list(payload, "dependencies")),
            parallel_group=_read_optional_string(payload, "parallel_group"),
            expected_artifacts=tuple(_read_path_list(payload, "expected_artifacts")),
            acceptance=tuple(AcceptanceCheck.from_raw(item) for item in _read_string_list(payload, "acceptance")),
        )


@dataclass(frozen=True, slots=True)
class TaskSplitPlan:
    schema_version: int
    task_id: str
    subtasks: tuple[TaskSplitSubtask, ...]

    def __post_init__(self) -> None:
        if self.schema_version not in {1, 2}:
            raise ValueError("Task split schema_version must be 1 or 2.")
        if not TASK_SPLIT_ID_PATTERN.fullmatch(self.task_id):
            raise ValueError(
                f"Invalid task split id '{self.task_id}'. "
                "Use lowercase letters, numbers, dots, underscores, or hyphens."
            )
        if not self.subtasks:
            raise ValueError("Task split plan must contain at least one subtask.")

    def as_mapping(self) -> dict[str, Any]:
        return {
            "split_plan": {
                "schema_version": self.schema_version,
                "task_id": self.task_id,
                "subtasks": [item.as_mapping() for item in self.subtasks],
            }
        }

    @classmethod
    def from_mapping(cls, payload: dict[str, Any]) -> TaskSplitPlan:
        if "split_plan" in payload:
            payload = payload["split_plan"]
        if not isinstance(payload, dict):
            raise ValueError("Task split plan must be a mapping.")

        schema_version = payload.get("schema_version")
        if not isinstance(schema_version, int):
            raise ValueError("Task split field 'schema_version' must be an integer.")

        subtasks_payload = payload.get("subtasks")
        if not isinstance(subtasks_payload, list):
            raise ValueError("Task split field 'subtasks' must be a list.")

        return cls(
            schema_version=schema_version,
            task_id=_read_string(payload, "task_id"),
            subtasks=tuple(TaskSplitSubtask.from_mapping(item) for item in subtasks_payload),
        )


def _read_string(payload: dict[str, Any], key: str) -> str:
    value = payload.get(key)
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"Task split field '{key}' must be a non-empty string.")
    return value.strip()


def _read_optional_string(payload: dict[str, Any], key: str) -> str | None:
    value = payload.get(key)
    if value is None:
        return None
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"Task split field '{key}' must be a non-empty string when provided.")
    return value.strip()


def _read_string_list(payload: dict[str, Any], key: str) -> list[str]:
    value = payload.get(key)
    if value is None:
        return []
    if not isinstance(value, list):
        raise ValueError(f"Task split field '{key}' must be a list.")
    items: list[str] = []
    for index, item in enumerate(value):
        if not isinstance(item, str) or not item.strip():
            raise ValueError(f"Task split field '{key}' entry {index} must be a non-empty string.")
        items.append(item.strip())
    return items


def _read_path_list(payload: dict[str, Any], key: str) -> list[DeclaredPath]:
    value = payload.get(key)
    if not isinstance(value, list):
        raise ValueError(f"Task split field '{key}' must be a list.")
    items: list[DeclaredPath] = []
    for index, item in enumerate(value):
        if not isinstance(item, str) or not item.strip():
            raise ValueError(f"Task split field '{key}' entry {index} must be a non-empty string.")
        items.append(DeclaredPath.from_raw(item))
    return items
