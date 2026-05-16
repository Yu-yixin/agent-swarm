from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import shutil
from typing import Any

from ..contracts import TaskSplitInput, TaskSplitPlan, TaskSplitSubtask
from .parallel_subtask_execution import (
    ParallelResourceLimits,
    ParallelSubtaskExecutionError,
    ParallelSubtaskExecutionRequest,
    ParallelSubtaskExecutionResult,
    ParallelSubtaskExecutionRunner,
)
from .task_split import TaskSplitPlanner, TaskSplitValidationError, TaskSplitValidator, load_task_split_input
from .yamlish import dump_yaml


PHASE_NAME = "planner_parallelism_v1"


@dataclass(slots=True)
class PlannerParallelismError(RuntimeError):
    code: str
    message: str

    def __post_init__(self) -> None:
        RuntimeError.__init__(self, self.message)


@dataclass(frozen=True, slots=True)
class PlannerParallelismRequest:
    repo_path: Path
    base_branch: str
    task_input: TaskSplitInput
    run_id: str
    output_root: Path
    artifact_root: Path
    resource_limits: ParallelResourceLimits
    plan_override: TaskSplitPlan | None = None


@dataclass(frozen=True, slots=True)
class PlannerParallelismResult:
    status: str
    task_id: str
    run_id: str
    planner_parallel_groups_path: Path
    validated_execution_layers_path: Path
    parallel_safety_report_path: Path
    final_gate_path: Path
    execution_result: ParallelSubtaskExecutionResult | None
    failure_reason: str | None = None


@dataclass(frozen=True, slots=True)
class ValidatedPlannerParallelism:
    execution_layers: tuple[tuple[str, ...], ...]
    group_order: tuple[str, ...]
    groups: dict[str, tuple[str, ...]]

    def as_layers_mapping(self, *, run_id: str, task_id: str) -> dict[str, Any]:
        return {
            "validated_execution_layers": {
                "schema_version": 1,
                "run_id": run_id,
                "phase": PHASE_NAME,
                "task_id": task_id,
                "layers": [list(layer) for layer in self.execution_layers],
                "group_order": [group for group in self.group_order],
            }
        }

    def as_safety_mapping(
        self,
        *,
        run_id: str,
        task_id: str,
        status: str,
        failure_reason: str | None,
    ) -> dict[str, Any]:
        return {
            "parallel_safety_report": {
                "schema_version": 1,
                "run_id": run_id,
                "phase": PHASE_NAME,
                "task_id": task_id,
                "status": status,
                "failure_reason": failure_reason,
                "groups": {
                    group: [subtask_id for subtask_id in members]
                    for group, members in self.groups.items()
                },
                "group_order": [group for group in self.group_order],
                "validated_execution_layers": [list(layer) for layer in self.execution_layers],
            }
        }


class PlannerParallelismValidator:
    def validate(self, plan: TaskSplitPlan) -> ValidatedPlannerParallelism:
        if plan.schema_version != 2:
            raise PlannerParallelismError(
                code="INVALID_SPLIT_PLAN_SCHEMA",
                message="Parallel groups require split plan schema_version 2.",
            )

        subtasks_by_id = {subtask.subtask_id: subtask for subtask in plan.subtasks}
        groups: dict[str, list[str]] = {}
        group_positions: dict[str, int] = {}

        for index, subtask in enumerate(plan.subtasks):
            if subtask.parallel_group is None:
                raise PlannerParallelismError(
                    code="MISSING_PARALLEL_METADATA",
                    message=f"Subtask {subtask.subtask_id} is missing required parallel_group metadata.",
                )
            if subtask.parallel_group not in groups:
                groups[subtask.parallel_group] = []
                group_positions[subtask.parallel_group] = index
            groups[subtask.parallel_group].append(subtask.subtask_id)

        ordered_groups = tuple(
            group
            for group, _index in sorted(group_positions.items(), key=lambda item: item[1])
        )

        for group, member_ids in groups.items():
            member_subtasks = [subtasks_by_id[subtask_id] for subtask_id in member_ids]
            for left_index, left in enumerate(member_subtasks):
                for right in member_subtasks[left_index + 1 :]:
                    for left_path in left.owned_paths:
                        for right_path in right.owned_paths:
                            if left_path.contains(right_path) or right_path.contains(left_path):
                                raise PlannerParallelismError(
                                    code="OWNERSHIP_CONFLICT",
                                    message=(
                                        f"Parallel group {group} is unsafe because {left.subtask_id} owns "
                                        f"{left_path.render()} which overlaps {right.subtask_id} ownership "
                                        f"of {right_path.render()}."
                                    ),
                                )

        execution_layers: list[tuple[str, ...]] = []
        for group in ordered_groups:
            execution_layers.append(tuple(groups[group]))

        for subtask in plan.subtasks:
            assert subtask.parallel_group is not None
            current_group_index = ordered_groups.index(subtask.parallel_group)
            for dependency_id in subtask.dependencies:
                dependency_group = subtasks_by_id[dependency_id].parallel_group
                assert dependency_group is not None
                dependency_group_index = ordered_groups.index(dependency_group)
                if dependency_group == subtask.parallel_group:
                    raise PlannerParallelismError(
                        code="DEPENDENCY_INSIDE_PARALLEL_GROUP",
                        message=(
                            f"Parallel group {subtask.parallel_group} is unsafe because "
                            f"{subtask.subtask_id} depends on {dependency_id} inside the same group."
                        ),
                    )
                if dependency_group_index >= current_group_index:
                    raise PlannerParallelismError(
                        code="INVALID_PARALLEL_GROUP_ORDER",
                        message=(
                            f"Parallel group order is invalid because dependency {dependency_id} appears in "
                            f"group {dependency_group} which is not scheduled before {subtask.subtask_id} "
                            f"group {subtask.parallel_group}."
                        ),
                    )

        return ValidatedPlannerParallelism(
            execution_layers=tuple(execution_layers),
            group_order=ordered_groups,
            groups={group: tuple(member_ids) for group, member_ids in groups.items()},
        )


class PlannerParallelismRunner:
    def __init__(
        self,
        *,
        planner: TaskSplitPlanner | None = None,
        task_split_validator: TaskSplitValidator | None = None,
        parallel_validator: PlannerParallelismValidator | None = None,
        executor: ParallelSubtaskExecutionRunner | None = None,
    ) -> None:
        self._planner = planner or TaskSplitPlanner()
        self._task_split_validator = task_split_validator or TaskSplitValidator()
        self._parallel_validator = parallel_validator or PlannerParallelismValidator()
        self._executor = executor or ParallelSubtaskExecutionRunner()

    def run(self, request: PlannerParallelismRequest) -> PlannerParallelismResult:
        task_id = request.task_input.task.task_id
        run_root = request.output_root / request.run_id
        supervisor_root = request.artifact_root / "supervisor"
        self._reset_output_paths(run_root=run_root, artifact_root=request.artifact_root)
        supervisor_root.mkdir(parents=True, exist_ok=True)

        planner_parallel_groups_path = supervisor_root / "planner_parallel_groups.yaml"
        validated_execution_layers_path = supervisor_root / "validated_execution_layers.yaml"
        parallel_safety_report_path = supervisor_root / "parallel_safety_report.yaml"
        final_gate_path = supervisor_root / "final_gate.yaml"

        plan = request.plan_override or self._planner.plan_with_parallel_groups(request.task_input)
        planner_parallel_groups_path.write_text(dump_yaml(plan.as_mapping()), encoding="utf-8")

        try:
            self._task_split_validator.validate(task_input=request.task_input, plan=plan)
            validated = self._parallel_validator.validate(plan)
        except (TaskSplitValidationError, PlannerParallelismError) as error:
            failure_reason = _failure_reason_for_error(error)
            validated_execution_layers_path.write_text(
                dump_yaml(_rejected_layers_payload(run_id=request.run_id, task_id=task_id, failure_reason=failure_reason)),
                encoding="utf-8",
            )
            parallel_safety_report_path.write_text(
                dump_yaml(_rejected_safety_payload(run_id=request.run_id, task_id=task_id, plan=plan, failure_reason=failure_reason)),
                encoding="utf-8",
            )
            final_gate_path.write_text(
                dump_yaml(
                    _final_gate_payload(
                        run_id=request.run_id,
                        task_id=task_id,
                        status="REJECT",
                        failure_reason=failure_reason,
                        safe_parallel_groups_executed=False,
                        planner_outputs_parallel_groups=_planner_outputs_parallel_groups(plan),
                        execution_result=None,
                    )
                ),
                encoding="utf-8",
            )
            return PlannerParallelismResult(
                status="REJECT",
                task_id=task_id,
                run_id=request.run_id,
                planner_parallel_groups_path=planner_parallel_groups_path,
                validated_execution_layers_path=validated_execution_layers_path,
                parallel_safety_report_path=parallel_safety_report_path,
                final_gate_path=final_gate_path,
                execution_result=None,
                failure_reason=failure_reason,
            )

        validated_execution_layers_path.write_text(
            dump_yaml(validated.as_layers_mapping(run_id=request.run_id, task_id=task_id)),
            encoding="utf-8",
        )
        parallel_safety_report_path.write_text(
            dump_yaml(validated.as_safety_mapping(run_id=request.run_id, task_id=task_id, status="ACCEPT", failure_reason=None)),
            encoding="utf-8",
        )

        execution_result = self._executor.run(
            ParallelSubtaskExecutionRequest(
                repo_path=request.repo_path,
                base_branch=request.base_branch,
                plan=plan,
                run_id=request.run_id,
                output_root=request.output_root,
                artifact_root=request.artifact_root,
                resource_limits=request.resource_limits,
                execution_layers_override=validated.execution_layers,
            )
        )
        final_gate_path.write_text(
            dump_yaml(
                _final_gate_payload(
                    run_id=request.run_id,
                    task_id=task_id,
                    status=execution_result.status,
                    failure_reason=_failure_reason_for_execution_result(execution_result),
                    safe_parallel_groups_executed=execution_result.status == "ACCEPT",
                    planner_outputs_parallel_groups=_planner_outputs_parallel_groups(plan),
                    execution_result=execution_result,
                )
            ),
            encoding="utf-8",
        )

        return PlannerParallelismResult(
            status=execution_result.status,
            task_id=task_id,
            run_id=request.run_id,
            planner_parallel_groups_path=planner_parallel_groups_path,
            validated_execution_layers_path=validated_execution_layers_path,
            parallel_safety_report_path=parallel_safety_report_path,
            final_gate_path=final_gate_path,
            execution_result=execution_result,
            failure_reason=_failure_reason_for_execution_result(execution_result),
        )

    def run_from_file(
        self,
        *,
        input_path: Path,
        repo_path: Path,
        base_branch: str,
        run_id: str,
        output_root: Path,
        artifact_root: Path,
        resource_limits: ParallelResourceLimits,
    ) -> PlannerParallelismResult:
        return self.run(
            PlannerParallelismRequest(
                repo_path=repo_path,
                base_branch=base_branch,
                task_input=load_task_split_input(input_path),
                run_id=run_id,
                output_root=output_root,
                artifact_root=artifact_root,
                resource_limits=resource_limits,
            )
        )

    def _reset_output_paths(self, *, run_root: Path, artifact_root: Path) -> None:
        if run_root.exists():
            shutil.rmtree(run_root)
        if artifact_root.exists():
            shutil.rmtree(artifact_root)


def _rejected_layers_payload(*, run_id: str, task_id: str, failure_reason: str) -> dict[str, Any]:
    return {
        "validated_execution_layers": {
            "schema_version": 1,
            "run_id": run_id,
            "phase": PHASE_NAME,
            "task_id": task_id,
            "status": "REJECT",
            "failure_reason": failure_reason,
            "layers": [],
        }
    }


def _rejected_safety_payload(
    *,
    run_id: str,
    task_id: str,
    plan: TaskSplitPlan,
    failure_reason: str,
) -> dict[str, Any]:
    return {
        "parallel_safety_report": {
            "schema_version": 1,
            "run_id": run_id,
            "phase": PHASE_NAME,
            "task_id": task_id,
            "status": "REJECT",
            "failure_reason": failure_reason,
            "groups": {
                subtask.subtask_id: [subtask.subtask_id]
                for subtask in plan.subtasks
            },
        }
    }


def _final_gate_payload(
    *,
    run_id: str,
    task_id: str,
    status: str,
    failure_reason: str | None,
    safe_parallel_groups_executed: bool,
    planner_outputs_parallel_groups: bool,
    execution_result: ParallelSubtaskExecutionResult | None,
) -> dict[str, Any]:
    passed_subtasks = list(execution_result.passed_subtasks) if execution_result is not None else []
    failed_subtasks = list(execution_result.failed_subtasks) if execution_result is not None else []
    skipped_subtasks = list(execution_result.skipped_subtasks) if execution_result is not None else []
    return {
        "final_gate": {
            "schema_version": 1,
            "run_id": run_id,
            "phase": PHASE_NAME,
            "task_id": task_id,
            "status": status,
            "failure_reason": failure_reason,
            "planner_outputs_parallel_groups": planner_outputs_parallel_groups,
            "executor_validates_parallel_groups": True,
            "safe_parallel_groups_executed": safe_parallel_groups_executed,
            "unsafe_parallel_groups_rejected_before_execution": execution_result is None and status == "REJECT",
            "passed_subtasks": passed_subtasks,
            "failed_subtasks": failed_subtasks,
            "skipped_subtasks": skipped_subtasks,
            "git_status_clean": execution_result.git_status_clean if execution_result is not None else True,
            "final_gate_written": True,
        }
    }


def _failure_reason_for_error(error: Exception) -> str:
    if isinstance(error, TaskSplitValidationError):
        if error.code == "OWNERSHIP_CONFLICT":
            return "ownership_violation"
        return "schema_error"
    if isinstance(error, PlannerParallelismError):
        if error.code == "OWNERSHIP_CONFLICT":
            return "ownership_violation"
        return "validation_failed"
    return "validation_failed"


def _failure_reason_for_execution_result(result: ParallelSubtaskExecutionResult) -> str | None:
    if result.status == "ACCEPT":
        return None
    for record in result.records:
        if record.reason == "worker_timeout":
            return "worker_timeout"
        if record.reason == "ownership_violation":
            return "ownership_violation"
        if record.reason == "missing_expected_artifact":
            return "missing_artifact"
        if record.reason == "dependency_failed":
            return "dependency_failed"
    if not result.git_status_clean:
        return "cleanup_failed"
    return "validation_failed"


def _planner_outputs_parallel_groups(plan: TaskSplitPlan) -> bool:
    return all(subtask.parallel_group is not None for subtask in plan.subtasks)
