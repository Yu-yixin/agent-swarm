from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import re

from ..contracts import AcceptanceCheck, DeclaredPath, TaskSplitDependency, TaskSplitInput, TaskSplitPlan, TaskSplitSubtask
from .yamlish import dump_yaml, parse_yaml_mapping


@dataclass(slots=True)
class TaskSplitValidationError(ValueError):
    code: str
    message: str

    def __post_init__(self) -> None:
        ValueError.__init__(self, self.message)


@dataclass(frozen=True, slots=True)
class ValidatedTaskSplitPlan:
    subtask_ids: tuple[str, ...]
    topological_order: tuple[str, ...]
    dependency_edges: tuple[TaskSplitDependency, ...]


class TaskSplitPlanner:
    def plan(self, task_input: TaskSplitInput, *, include_parallel_groups: bool = False) -> TaskSplitPlan:
        subtasks: list[TaskSplitSubtask] = []
        ordered_outputs = sorted(task_input.task.expected_outputs, key=lambda item: (_phase_rank(item), item.render()))
        phase_subtask_ids: dict[int, list[str]] = {}

        for output in ordered_outputs:
            phase = _phase_rank(output)
            subtask_id = _subtask_id_for_path(output)
            dependencies = tuple(
                dependency_id
                for dependency_phase in sorted(phase_subtask_ids)
                if dependency_phase < phase
                for dependency_id in phase_subtask_ids[dependency_phase]
            )
            owned_paths = (output,)
            read_paths = _build_read_paths(task_input=task_input, owned_paths=owned_paths)
            subtasks.append(
                TaskSplitSubtask(
                    subtask_id=subtask_id,
                    role="worker",
                    goal=_goal_for_output(output),
                    owned_paths=owned_paths,
                    read_paths=read_paths,
                    dependencies=dependencies,
                    parallel_group=f"phase_{phase}" if include_parallel_groups else None,
                    expected_artifacts=(output,),
                    acceptance=_acceptance_for_output(output),
                )
            )
            phase_subtask_ids.setdefault(phase, []).append(subtask_id)

        plan = TaskSplitPlan(
            schema_version=2 if include_parallel_groups else 1,
            task_id=task_input.task.task_id,
            subtasks=tuple(subtasks),
        )
        TaskSplitValidator().validate(task_input=task_input, plan=plan)
        return plan

    def plan_from_file(self, input_path: Path) -> TaskSplitPlan:
        return self.plan(load_task_split_input(input_path))

    def plan_with_parallel_groups(self, task_input: TaskSplitInput) -> TaskSplitPlan:
        return self.plan(task_input, include_parallel_groups=True)

    def render_yaml(self, task_input: TaskSplitInput) -> str:
        return dump_yaml(self.plan(task_input).as_mapping())

    def render_plan_yaml(self, plan: TaskSplitPlan) -> str:
        return dump_yaml(plan.as_mapping())


class TaskSplitValidator:
    def validate(self, *, task_input: TaskSplitInput, plan: TaskSplitPlan) -> ValidatedTaskSplitPlan:
        if plan.task_id != task_input.task.task_id:
            raise TaskSplitValidationError(
                code="INVALID_TASK_SPLIT_PLAN",
                message=f"Split plan task_id {plan.task_id} does not match input task id {task_input.task.task_id}.",
            )

        subtasks_by_id: dict[str, TaskSplitSubtask] = {}
        declared_order: dict[str, int] = {}
        for index, subtask in enumerate(plan.subtasks):
            if subtask.subtask_id in subtasks_by_id:
                raise TaskSplitValidationError(
                    code="INVALID_TASK_SPLIT_PLAN",
                    message=f"Duplicate subtask id declared: {subtask.subtask_id}",
                )
            subtasks_by_id[subtask.subtask_id] = subtask
            declared_order[subtask.subtask_id] = index

        allowed_paths = tuple(task_input.task.allowed_paths)
        ownership_registry: list[tuple[str, DeclaredPath]] = []
        dependency_map: dict[str, tuple[str, ...]] = {}
        dependency_edges: list[TaskSplitDependency] = []
        for subtask in plan.subtasks:
            for owned_path in subtask.owned_paths:
                if not any(allowed_path.contains(owned_path) for allowed_path in allowed_paths):
                    raise TaskSplitValidationError(
                        code="OWNED_PATH_OUTSIDE_ALLOWED_PATHS",
                        message=(
                            f"Subtask {subtask.subtask_id} owns path {owned_path.render()} "
                            "outside declared allowed_paths."
                        ),
                    )
                for other_subtask_id, other_path in ownership_registry:
                    if _paths_overlap(owned_path, other_path):
                        raise TaskSplitValidationError(
                            code="OWNERSHIP_CONFLICT",
                            message=(
                                f"Subtask {subtask.subtask_id} owns {owned_path.render()} which conflicts with "
                                f"{other_subtask_id} ownership of {other_path.render()}."
                            ),
                        )
                ownership_registry.append((subtask.subtask_id, owned_path))

            for artifact in subtask.expected_artifacts:
                if not any(owned_path.contains(artifact) for owned_path in subtask.owned_paths):
                    raise TaskSplitValidationError(
                        code="ARTIFACT_OUTSIDE_OWNED_PATHS",
                        message=(
                            f"Subtask {subtask.subtask_id} declares expected artifact {artifact.render()} "
                            "outside owned_paths."
                        ),
                    )

            dependencies = tuple(subtask.dependencies)
            for dependency_id in dependencies:
                if dependency_id not in subtasks_by_id:
                    raise TaskSplitValidationError(
                        code="MISSING_DEPENDENCY",
                        message=f"Subtask {subtask.subtask_id} depends on unknown subtask {dependency_id}.",
                    )
                dependency_edges.append(
                    TaskSplitDependency(
                        upstream_id=dependency_id,
                        downstream_id=subtask.subtask_id,
                    )
                )
            dependency_map[subtask.subtask_id] = dependencies

        remaining_dependencies = {
            subtask_id: set(dependencies) for subtask_id, dependencies in dependency_map.items()
        }
        remaining_subtasks = set(subtasks_by_id)
        topological_order: list[str] = []

        while remaining_subtasks:
            ready = sorted(
                (subtask_id for subtask_id in remaining_subtasks if not remaining_dependencies[subtask_id]),
                key=lambda subtask_id: declared_order[subtask_id],
            )
            if not ready:
                cycle_members = sorted(remaining_subtasks, key=lambda subtask_id: declared_order[subtask_id])
                raise TaskSplitValidationError(
                    code="DEPENDENCY_CYCLE_DETECTED",
                    message="Task split plan contains a dependency cycle: " + ", ".join(cycle_members),
                )
            for subtask_id in ready:
                topological_order.append(subtask_id)
                remaining_subtasks.remove(subtask_id)
            for dependency_ids in remaining_dependencies.values():
                dependency_ids.difference_update(ready)

        return ValidatedTaskSplitPlan(
            subtask_ids=tuple(subtask.subtask_id for subtask in plan.subtasks),
            topological_order=tuple(topological_order),
            dependency_edges=tuple(dependency_edges),
        )


def load_task_split_input(path: Path) -> TaskSplitInput:
    return TaskSplitInput.from_mapping(parse_yaml_mapping(path.read_text(encoding="utf-8")))


def write_task_split_plan(path: Path, plan: TaskSplitPlan) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(dump_yaml(plan.as_mapping()), encoding="utf-8")


def _acceptance_for_output(output: DeclaredPath) -> tuple[AcceptanceCheck, ...]:
    checks = [AcceptanceCheck(text=f"{output.render()} exists")]
    if _phase_rank(output) == 2:
        checks.append(AcceptanceCheck(text=f"{output.render()} summarizes deterministic validation evidence"))
    else:
        checks.append(AcceptanceCheck(text=f"{output.render()} is reproducible from the declared task input"))
    checks.append(AcceptanceCheck(text="task does not write outside declared owned_paths"))
    return tuple(checks)


def _build_read_paths(*, task_input: TaskSplitInput, owned_paths: tuple[DeclaredPath, ...]) -> tuple[DeclaredPath, ...]:
    candidates: dict[str, DeclaredPath] = {}
    for candidate in task_input.task.allowed_paths:
        if any(candidate.contains(owned_path) or owned_path.contains(candidate) for owned_path in owned_paths):
            continue
        candidates[candidate.render()] = candidate
    for baseline in ("src/", "tests/"):
        baseline_path = DeclaredPath.from_raw(baseline)
        if any(owned_path.contains(baseline_path) or baseline_path.contains(owned_path) for owned_path in owned_paths):
            continue
        candidates.setdefault(baseline_path.render(), baseline_path)
    return tuple(candidates[key] for key in sorted(candidates))


def _goal_for_output(output: DeclaredPath) -> str:
    rendered = output.render()
    phase = _phase_rank(output)
    if phase == 0:
        return f"Create executable artifact at {rendered}"
    if phase == 1:
        return f"Add deterministic validation coverage in {rendered}"
    if phase == 2:
        return f"Document deterministic validation evidence in {rendered}"
    return f"Create artifact at {rendered}"


def _paths_overlap(left: DeclaredPath, right: DeclaredPath) -> bool:
    return left.contains(right) or right.contains(left)


def _phase_rank(path: DeclaredPath) -> int:
    normalized = path.normalized
    if normalized.startswith("src/") or normalized.startswith("scripts/"):
        return 0
    if normalized.startswith("tests/"):
        return 1
    if normalized.startswith("reports/"):
        return 2
    return 3


def _subtask_id_for_path(path: DeclaredPath) -> str:
    stem = path.normalized.rsplit("/", 1)[-1]
    if "." in stem:
        stem = stem.rsplit(".", 1)[0]
    prefix = path.normalized.rsplit("/", 1)[0] if "/" in path.normalized else ""
    base = stem if prefix == "" else f"{prefix}_{stem}"
    normalized = re.sub(r"[^a-z0-9]+", "_", base.lower()).strip("_")
    return f"write_{normalized}"
