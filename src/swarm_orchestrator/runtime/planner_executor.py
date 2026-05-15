from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import shutil
from typing import Any

from ..contracts import TaskSplitInput, TaskSplitPlan
from .subtask_execution import SubtaskExecutionError, SubtaskExecutionRequest, SubtaskExecutionResult, SubtaskExecutionRunner
from .task_split import (
    TaskSplitPlanner,
    TaskSplitValidationError,
    TaskSplitValidator,
    load_task_split_input,
)
from .yamlish import dump_yaml


PHASE_NAME = "planner_to_executor_integration_v1"


@dataclass(slots=True)
class PlannerExecutorIntegrationError(RuntimeError):
    code: str
    message: str

    def __post_init__(self) -> None:
        RuntimeError.__init__(self, self.message)


@dataclass(frozen=True, slots=True)
class PlannerExecutorRequest:
    repo_path: Path
    base_branch: str
    task_input: TaskSplitInput
    run_id: str
    output_root: Path
    artifact_root: Path
    plan_override: TaskSplitPlan | None = None


@dataclass(frozen=True, slots=True)
class PlannerExecutorResult:
    status: str
    task_id: str
    run_id: str
    planner_output_contract_matches_executor_input_contract: bool
    high_level_task_path: Path
    split_plan_path: Path
    trace_path: Path
    final_gate_path: Path
    execution_result: SubtaskExecutionResult | None
    failure_reason: str | None = None


class PlannerExecutorRunner:
    def __init__(
        self,
        *,
        planner: TaskSplitPlanner | None = None,
        validator: TaskSplitValidator | None = None,
        executor: SubtaskExecutionRunner | None = None,
    ) -> None:
        self._planner = planner or TaskSplitPlanner()
        self._validator = validator or TaskSplitValidator()
        self._executor = executor or SubtaskExecutionRunner()

    def run(self, request: PlannerExecutorRequest) -> PlannerExecutorResult:
        task_id = request.task_input.task.task_id
        run_root = request.output_root / request.run_id
        supervisor_root = request.artifact_root / "supervisor"
        self._reset_output_paths(run_root=run_root, artifact_root=request.artifact_root)
        supervisor_root.mkdir(parents=True, exist_ok=True)

        high_level_task_path = supervisor_root / "high_level_task.yaml"
        split_plan_path = supervisor_root / "split_plan.yaml"
        trace_path = supervisor_root / "subtask_execution_trace.yaml"
        final_gate_path = supervisor_root / "final_gate.yaml"

        high_level_task_path.write_text(dump_yaml(request.task_input.as_mapping()), encoding="utf-8")

        plan = request.plan_override or self._planner.plan(request.task_input)
        split_plan_path.write_text(dump_yaml(plan.as_mapping()), encoding="utf-8")

        try:
            self._validator.validate(task_input=request.task_input, plan=plan)
        except TaskSplitValidationError as error:
            failure_reason = _failure_reason_for_validation_error(error.code)
            trace_payload = _build_trace_payload(
                run_id=request.run_id,
                task_id=task_id,
                final_gate_status="REJECT",
                subtasks=plan.subtasks,
                execution_result=None,
                pre_execution_failure=failure_reason,
            )
            final_gate_payload = _build_final_gate_payload(
                run_id=request.run_id,
                task_id=task_id,
                status="REJECT",
                planner_output_contract_matches_executor_input_contract=False,
                failure_reason=failure_reason,
                artifact_paths=_artifact_paths(
                    high_level_task_path=high_level_task_path,
                    split_plan_path=split_plan_path,
                    trace_path=trace_path,
                    final_gate_path=final_gate_path,
                ),
                execution_result=None,
            )
            trace_path.write_text(dump_yaml(trace_payload), encoding="utf-8")
            final_gate_path.write_text(dump_yaml(final_gate_payload), encoding="utf-8")
            return PlannerExecutorResult(
                status="REJECT",
                task_id=task_id,
                run_id=request.run_id,
                planner_output_contract_matches_executor_input_contract=False,
                high_level_task_path=high_level_task_path,
                split_plan_path=split_plan_path,
                trace_path=trace_path,
                final_gate_path=final_gate_path,
                execution_result=None,
                failure_reason=failure_reason,
            )

        execution_result = self._executor.run(
            SubtaskExecutionRequest(
                repo_path=request.repo_path,
                base_branch=request.base_branch,
                plan=plan,
                run_id=request.run_id,
                output_root=request.output_root,
                artifact_root=request.artifact_root,
            )
        )
        trace_payload = _build_trace_payload(
            run_id=request.run_id,
            task_id=task_id,
            final_gate_status=execution_result.status,
            subtasks=plan.subtasks,
            execution_result=execution_result,
            pre_execution_failure=None,
        )
        failure_reason = _result_failure_reason(execution_result)
        final_gate_payload = _build_final_gate_payload(
            run_id=request.run_id,
            task_id=task_id,
            status=execution_result.status,
            planner_output_contract_matches_executor_input_contract=True,
            failure_reason=failure_reason,
            artifact_paths=_artifact_paths(
                high_level_task_path=high_level_task_path,
                split_plan_path=split_plan_path,
                trace_path=trace_path,
                final_gate_path=final_gate_path,
            ),
            execution_result=execution_result,
        )
        trace_path.write_text(dump_yaml(trace_payload), encoding="utf-8")
        final_gate_path.write_text(dump_yaml(final_gate_payload), encoding="utf-8")

        return PlannerExecutorResult(
            status=execution_result.status,
            task_id=task_id,
            run_id=request.run_id,
            planner_output_contract_matches_executor_input_contract=True,
            high_level_task_path=high_level_task_path,
            split_plan_path=split_plan_path,
            trace_path=trace_path,
            final_gate_path=final_gate_path,
            execution_result=execution_result,
            failure_reason=failure_reason,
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
    ) -> PlannerExecutorResult:
        return self.run(
            PlannerExecutorRequest(
                repo_path=repo_path,
                base_branch=base_branch,
                task_input=load_task_split_input(input_path),
                run_id=run_id,
                output_root=output_root,
                artifact_root=artifact_root,
            )
        )

    def _reset_output_paths(self, *, run_root: Path, artifact_root: Path) -> None:
        if run_root.exists():
            shutil.rmtree(run_root)
        if artifact_root.exists():
            shutil.rmtree(artifact_root)


def _build_trace_payload(
    *,
    run_id: str,
    task_id: str,
    final_gate_status: str,
    subtasks: tuple[Any, ...],
    execution_result: SubtaskExecutionResult | None,
    pre_execution_failure: str | None,
) -> dict[str, Any]:
    records_by_id = {}
    if execution_result is not None:
        records_by_id = {record.subtask_id: record for record in execution_result.records}

    entries: list[dict[str, Any]] = []
    for subtask in subtasks:
        record = records_by_id.get(subtask.subtask_id)
        if record is None:
            failure_reason = pre_execution_failure
            decision_reason = (
                "rejected_before_execution"
                if pre_execution_failure is not None
                else "planned_but_not_executed"
            )
            status = "REJECTED"
            produced_artifacts: list[str] = []
        else:
            failure_reason = _normalize_record_failure_reason(record.reason)
            decision_reason = _decision_reason(record)
            status = record.status
            produced_artifacts = [artifact for artifact in record.produced_artifacts]
        entries.append(
            {
                "schema_version": 1,
                "run_id": run_id,
                "phase": PHASE_NAME,
                "task_id": task_id,
                "subtask_id": subtask.subtask_id,
                "decision_reason": decision_reason,
                "failure_reason": failure_reason,
                "artifact_paths": [
                    artifact.render() for artifact in subtask.expected_artifacts
                ],
                "produced_artifacts": produced_artifacts,
                "final_gate_status": final_gate_status,
                "status": status,
            }
        )

    return {
        "subtask_execution_trace": {
            "schema_version": 1,
            "run_id": run_id,
            "phase": PHASE_NAME,
            "task_id": task_id,
            "final_gate_status": final_gate_status,
            "entries": entries,
        }
    }


def _build_final_gate_payload(
    *,
    run_id: str,
    task_id: str,
    status: str,
    planner_output_contract_matches_executor_input_contract: bool,
    failure_reason: str | None,
    artifact_paths: list[str],
    execution_result: SubtaskExecutionResult | None,
) -> dict[str, Any]:
    passed_subtasks = list(execution_result.passed_subtasks) if execution_result is not None else []
    failed_subtasks = list(execution_result.failed_subtasks) if execution_result is not None else []
    skipped_subtasks = list(execution_result.skipped_subtasks) if execution_result is not None else []
    git_status_clean = execution_result.git_status_clean if execution_result is not None else True
    expected_artifacts_complete = (
        execution_result.expected_artifacts_complete if execution_result is not None else False
    )
    ownership_clean = execution_result.ownership_clean if execution_result is not None else False
    decision_reason = (
        "planner_output_validated_and_executed"
        if status == "ACCEPT"
        else "planner_output_rejected_or_execution_failed"
    )
    return {
        "final_gate": {
            "schema_version": 1,
            "run_id": run_id,
            "phase": PHASE_NAME,
            "task_id": task_id,
            "status": status,
            "decision_reason": decision_reason,
            "failure_reason": failure_reason,
            "artifact_paths": artifact_paths,
            "final_gate_status": status,
            "planner_output_contract_matches_executor_input_contract": (
                planner_output_contract_matches_executor_input_contract
            ),
            "passed_subtasks": passed_subtasks,
            "failed_subtasks": failed_subtasks,
            "skipped_subtasks": skipped_subtasks,
            "ownership_clean": ownership_clean,
            "expected_artifacts_complete": expected_artifacts_complete,
            "git_status_clean": git_status_clean,
        }
    }


def _artifact_paths(
    *,
    high_level_task_path: Path,
    split_plan_path: Path,
    trace_path: Path,
    final_gate_path: Path,
) -> list[str]:
    return [
        str(high_level_task_path),
        str(split_plan_path),
        str(trace_path),
        str(final_gate_path),
    ]


def _failure_reason_for_validation_error(code: str) -> str:
    if code in {"OWNERSHIP_CONFLICT", "OWNED_PATH_OUTSIDE_ALLOWED_PATHS", "ARTIFACT_OUTSIDE_OWNED_PATHS"}:
        return "ownership_violation"
    return "schema_error"


def _decision_reason(record: Any) -> str:
    if record.status == "PASS":
        return "serial_execution_passed"
    if record.status == "SKIPPED":
        return "blocked_by_failed_dependency"
    if _normalize_record_failure_reason(record.reason) == "missing_artifact":
        return "expected_artifact_missing_after_execution"
    if _normalize_record_failure_reason(record.reason) == "ownership_violation":
        return "ownership_violation_detected_after_execution"
    if _normalize_record_failure_reason(record.reason) == "dependency_failed":
        return "dependency_inputs_unavailable"
    return "serial_execution_failed"


def _normalize_record_failure_reason(reason: str | None) -> str | None:
    if reason is None:
        return None
    if reason.startswith("skipped_after_failure:"):
        return "dependency_failed"
    if reason in {"missing_expected_artifact", "dependency_artifact_missing"}:
        return "missing_artifact"
    if reason == "ownership_violation":
        return "ownership_violation"
    if reason in {"workspace_dirty_before_execution", "invalid_split_plan_schema"}:
        return "validation_failed"
    return "worker_runtime_error"


def _result_failure_reason(result: SubtaskExecutionResult) -> str | None:
    if result.status == "ACCEPT":
        return None
    for record in result.records:
        failure_reason = _normalize_record_failure_reason(record.reason)
        if failure_reason is not None:
            return failure_reason
    if not result.git_status_clean:
        return "cleanup_failed"
    if not result.expected_artifacts_complete:
        return "missing_artifact"
    if not result.ownership_clean:
        return "ownership_violation"
    return "validation_failed"
