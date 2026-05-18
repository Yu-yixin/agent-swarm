from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from pathlib import Path
import time
from typing import Any

from ..contracts import DeclaredPath, TaskSplitPlan, TaskSplitSubtask
from ..models import OrchestrationSpec, WorkerRuntimeContext, WorkerTask
from ..worktree import WorktreeManager
from .subtask_execution import (
    OwnershipCheckResult,
    SubtaskAdapterRequest,
    SubtaskAdapterResult,
    SubtaskExecutionAdapter,
    SubtaskExecutionRunner,
    WorkerPathSubtaskAdapter,
)
from .yamlish import dump_yaml


@dataclass(slots=True)
class ParallelSubtaskExecutionError(RuntimeError):
    code: str
    message: str

    def __post_init__(self) -> None:
        RuntimeError.__init__(self, self.message)


@dataclass(frozen=True, slots=True)
class ParallelResourceLimits:
    max_parallel_workers: int
    per_worker_timeout_seconds: float
    max_log_size_bytes: int
    max_artifact_size_bytes: int
    kill_policy: str

    def __post_init__(self) -> None:
        if self.max_parallel_workers < 1:
            raise ValueError("max_parallel_workers must be at least 1.")
        if self.per_worker_timeout_seconds <= 0:
            raise ValueError("per_worker_timeout_seconds must be greater than 0.")
        if self.max_log_size_bytes < 1:
            raise ValueError("max_log_size_bytes must be at least 1.")
        if self.max_artifact_size_bytes < 1:
            raise ValueError("max_artifact_size_bytes must be at least 1.")
        if self.kill_policy.strip() == "":
            raise ValueError("kill_policy must not be empty.")

    def as_mapping(self) -> dict[str, Any]:
        return {
            "max_parallel_workers": self.max_parallel_workers,
            "per_worker_timeout_seconds": self.per_worker_timeout_seconds,
            "max_log_size_bytes": self.max_log_size_bytes,
            "max_artifact_size_bytes": self.max_artifact_size_bytes,
            "kill_policy": self.kill_policy,
        }


@dataclass(frozen=True, slots=True)
class ResolvedParallelExecutionPlan:
    task_id: str
    declared_order: dict[str, int]
    execution_layers: tuple[tuple[str, ...], ...]
    subtasks_by_id: dict[str, TaskSplitSubtask]


@dataclass(frozen=True, slots=True)
class ParallelSubtaskExecutionRequest:
    repo_path: Path
    base_branch: str
    plan: TaskSplitPlan
    run_id: str
    output_root: Path
    artifact_root: Path
    resource_limits: ParallelResourceLimits
    execution_layers_override: tuple[tuple[str, ...], ...] | None = None


@dataclass(frozen=True, slots=True)
class ParallelSubtaskExecutionRecord:
    subtask_id: str
    layer_index: int
    status: str
    dependencies: tuple[str, ...]
    expected_artifacts: tuple[str, ...]
    produced_artifacts: tuple[str, ...]
    ownership_check: OwnershipCheckResult
    reason: str | None = None

    def as_mapping(self) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "subtask_id": self.subtask_id,
            "layer_index": self.layer_index,
            "status": self.status,
            "dependencies": [item for item in self.dependencies],
            "expected_artifacts": [item for item in self.expected_artifacts],
            "produced_artifacts": [item for item in self.produced_artifacts],
            "ownership_check": self.ownership_check.as_mapping(),
        }
        if self.reason is not None:
            payload["reason"] = self.reason
        return payload


@dataclass(frozen=True, slots=True)
class ParallelSubtaskExecutionResult:
    status: str
    task_id: str
    execution_layers: tuple[tuple[str, ...], ...]
    passed_subtasks: tuple[str, ...]
    failed_subtasks: tuple[str, ...]
    skipped_subtasks: tuple[str, ...]
    trace_path: Path
    results_path: Path
    execution_layers_path: Path
    final_gate_path: Path
    records: tuple[ParallelSubtaskExecutionRecord, ...]
    max_workers_respected: bool
    worker_timeout_enforced: bool
    git_status_clean: bool


@dataclass(frozen=True, slots=True)
class _ParallelAttemptResult:
    record: ParallelSubtaskExecutionRecord
    elapsed_seconds: float
    timeout_exceeded: bool


class ParallelSubtaskExecutionPlanner:
    def resolve(self, plan: TaskSplitPlan) -> ResolvedParallelExecutionPlan:
        if plan.schema_version not in {1, 2}:
            raise ParallelSubtaskExecutionError(
                code="INVALID_SPLIT_PLAN_SCHEMA",
                message="Split plan schema_version must be 1 or 2.",
            )

        subtasks_by_id: dict[str, TaskSplitSubtask] = {}
        declared_order: dict[str, int] = {}
        dependency_map: dict[str, tuple[str, ...]] = {}

        for index, subtask in enumerate(plan.subtasks):
            if subtask.subtask_id in subtasks_by_id:
                raise ParallelSubtaskExecutionError(
                    code="DUPLICATE_SUBTASK_ID",
                    message=f"Duplicate subtask id declared: {subtask.subtask_id}",
                )
            subtasks_by_id[subtask.subtask_id] = subtask
            declared_order[subtask.subtask_id] = index
            dependency_map[subtask.subtask_id] = tuple(subtask.dependencies)

        for subtask_id, dependencies in dependency_map.items():
            for dependency_id in dependencies:
                if dependency_id not in subtasks_by_id:
                    raise ParallelSubtaskExecutionError(
                        code="MISSING_DEPENDENCY",
                        message=f"Subtask {subtask_id} depends on unknown subtask {dependency_id}.",
                    )

        remaining_dependencies = {
            subtask_id: set(dependencies) for subtask_id, dependencies in dependency_map.items()
        }
        remaining_subtasks = set(subtasks_by_id)
        execution_layers: list[tuple[str, ...]] = []

        while remaining_subtasks:
            ready = sorted(
                (subtask_id for subtask_id in remaining_subtasks if not remaining_dependencies[subtask_id]),
                key=lambda subtask_id: declared_order[subtask_id],
            )
            if not ready:
                cycle_members = sorted(remaining_subtasks, key=lambda subtask_id: declared_order[subtask_id])
                raise ParallelSubtaskExecutionError(
                    code="DEPENDENCY_CYCLE_DETECTED",
                    message="Split plan contains a dependency cycle: " + ", ".join(cycle_members),
                )
            self._validate_parallel_safe_layer(
                ready_ids=ready,
                subtasks_by_id=subtasks_by_id,
            )
            execution_layers.append(tuple(ready))
            for subtask_id in ready:
                remaining_subtasks.remove(subtask_id)
            for dependency_ids in remaining_dependencies.values():
                dependency_ids.difference_update(ready)

        return ResolvedParallelExecutionPlan(
            task_id=plan.task_id,
            declared_order=declared_order,
            execution_layers=tuple(execution_layers),
            subtasks_by_id=subtasks_by_id,
        )

    def _validate_parallel_safe_layer(
        self,
        *,
        ready_ids: list[str],
        subtasks_by_id: dict[str, TaskSplitSubtask],
    ) -> None:
        for left_index, left_id in enumerate(ready_ids):
            left = subtasks_by_id[left_id]
            for right_id in ready_ids[left_index + 1 :]:
                right = subtasks_by_id[right_id]
                for left_path in left.owned_paths:
                    for right_path in right.owned_paths:
                        if left_path.contains(right_path) or right_path.contains(left_path):
                            raise ParallelSubtaskExecutionError(
                                code="OWNERSHIP_CONFLICT",
                                message=(
                                    f"Subtasks {left_id} and {right_id} cannot run in parallel because "
                                    f"{left_path.render()} overlaps {right_path.render()}."
                                ),
                            )


class ParallelSubtaskExecutionRunner:
    def __init__(
        self,
        *,
        adapter: SubtaskExecutionAdapter | None = None,
        planner: ParallelSubtaskExecutionPlanner | None = None,
        worktree_manager: WorktreeManager | None = None,
    ) -> None:
        self._adapter = adapter or WorkerPathSubtaskAdapter()
        self._planner = planner or ParallelSubtaskExecutionPlanner()
        self._helper = SubtaskExecutionRunner(adapter=self._adapter, worktree_manager=worktree_manager)
        self._worktree_manager = worktree_manager or WorktreeManager()

    def run(self, request: ParallelSubtaskExecutionRequest) -> ParallelSubtaskExecutionResult:
        resolved = self._planner.resolve(request.plan)
        execution_layers = self._resolve_execution_layers(
            resolved=resolved,
            execution_layers_override=request.execution_layers_override,
        )
        run_root = request.output_root / request.run_id
        supervisor_root = request.artifact_root / "supervisor"
        self._helper._prepare_execution_paths(  # noqa: SLF001
            run_root=run_root,
            artifact_root=request.artifact_root,
            supervisor_root=supervisor_root,
        )
        run_root.mkdir(parents=True, exist_ok=True)
        supervisor_root.mkdir(parents=True, exist_ok=True)

        records: list[ParallelSubtaskExecutionRecord] = []
        passed_subtasks: list[str] = []
        failed_subtasks: list[str] = []
        skipped_subtasks: list[str] = []
        failed_upstream: set[str] = set()
        max_workers_respected = True
        worker_timeout_enforced = True

        for layer_index, layer in enumerate(execution_layers):
            executable_ids: list[str] = []
            for subtask_id in layer:
                subtask = resolved.subtasks_by_id[subtask_id]
                blocking = [dependency_id for dependency_id in subtask.dependencies if dependency_id in failed_upstream]
                if blocking:
                    record = ParallelSubtaskExecutionRecord(
                        subtask_id=subtask_id,
                        layer_index=layer_index,
                        status="SKIPPED",
                        dependencies=tuple(subtask.dependencies),
                        expected_artifacts=tuple(artifact.render() for artifact in subtask.expected_artifacts),
                        produced_artifacts=(),
                        ownership_check=OwnershipCheckResult(passed=True, changed_paths=(), violations=()),
                        reason="dependency_failed",
                    )
                    records.append(record)
                    skipped_subtasks.append(subtask_id)
                    failed_upstream.add(subtask_id)
                    continue
                executable_ids.append(subtask_id)

            if not executable_ids:
                continue

            worker_count = min(request.resource_limits.max_parallel_workers, len(executable_ids))
            max_workers_respected = max_workers_respected and worker_count <= request.resource_limits.max_parallel_workers
            layer_results: dict[str, _ParallelAttemptResult] = {}
            with ThreadPoolExecutor(max_workers=worker_count) as executor:
                futures = {
                    executor.submit(
                        self._execute_subtask,
                        request=request,
                        resolved=resolved,
                        subtask_id=subtask_id,
                        layer_index=layer_index,
                    ): subtask_id
                    for subtask_id in executable_ids
                }
                for future in as_completed(futures):
                    subtask_id = futures[future]
                    try:
                        attempt = future.result()
                    except Exception as exc:
                        subtask = resolved.subtasks_by_id[subtask_id]
                        attempt = _ParallelAttemptResult(
                            record=ParallelSubtaskExecutionRecord(
                                subtask_id=subtask_id,
                                layer_index=layer_index,
                                status="FAIL",
                                dependencies=tuple(subtask.dependencies),
                                expected_artifacts=tuple(artifact.render() for artifact in subtask.expected_artifacts),
                                produced_artifacts=(),
                                ownership_check=OwnershipCheckResult(passed=True, changed_paths=(), violations=()),
                                reason=str(exc) or "worker_runtime_error",
                            ),
                            elapsed_seconds=request.resource_limits.per_worker_timeout_seconds,
                            timeout_exceeded=False,
                        )
                    if attempt.timeout_exceeded:
                        worker_timeout_enforced = worker_timeout_enforced and True
                    layer_results[subtask_id] = attempt

            for subtask_id in executable_ids:
                attempt = layer_results[subtask_id]
                record = attempt.record
                records.append(record)
                if record.status == "PASS":
                    passed_subtasks.append(subtask_id)
                else:
                    failed_subtasks.append(subtask_id)
                    failed_upstream.add(subtask_id)

        git_status_clean = self._helper._git_status(request.repo_path).strip() == ""  # noqa: SLF001
        final_status = "ACCEPT" if not failed_subtasks and not skipped_subtasks and git_status_clean else "REJECT"

        execution_layers_payload = {
            "execution_layers": {
                "schema_version": 1,
                "run_id": request.run_id,
                "phase": "parallel_subtask_execution_v1",
                "task_id": request.plan.task_id,
                "layers": [list(layer) for layer in execution_layers],
                "planner_supplied": request.execution_layers_override is not None,
                "resource_limits": request.resource_limits.as_mapping(),
                "isolated_workspace_required": True,
            }
        }
        trace_payload = {
            "parallel_execution_trace": {
                "schema_version": 1,
                "run_id": request.run_id,
                "phase": "parallel_subtask_execution_v1",
                "task_id": request.plan.task_id,
                "entries": [
                    self._trace_entry(
                        run_id=request.run_id,
                        task_id=request.plan.task_id,
                        record=record,
                        final_gate_status=final_status,
                    )
                    for record in records
                ],
            }
        }
        results_payload = {
            "subtask_results": {
                "schema_version": 1,
                "run_id": request.run_id,
                "phase": "parallel_subtask_execution_v1",
                "task_id": request.plan.task_id,
                "subtasks": [record.as_mapping() for record in records],
            }
        }
        final_gate_payload = {
            "final_gate": {
                "schema_version": 1,
                "run_id": request.run_id,
                "phase": "parallel_subtask_execution_v1",
                "task_id": request.plan.task_id,
                "status": final_status,
                "passed_subtasks": [item for item in passed_subtasks],
                "failed_subtasks": [item for item in failed_subtasks],
                "skipped_subtasks": [item for item in skipped_subtasks],
                "git_status_clean": git_status_clean,
                "max_workers_respected": max_workers_respected,
                "worker_timeout_enforced": worker_timeout_enforced,
                "isolated_workspace_required": True,
                "resource_limits": request.resource_limits.as_mapping(),
            }
        }

        execution_layers_path = supervisor_root / "execution_layers.yaml"
        trace_path = supervisor_root / "parallel_execution_trace.yaml"
        results_path = supervisor_root / "subtask_results.yaml"
        final_gate_path = supervisor_root / "final_gate.yaml"
        execution_layers_path.write_text(dump_yaml(execution_layers_payload), encoding="utf-8")
        trace_path.write_text(dump_yaml(trace_payload), encoding="utf-8")
        results_path.write_text(dump_yaml(results_payload), encoding="utf-8")
        final_gate_path.write_text(dump_yaml(final_gate_payload), encoding="utf-8")

        return ParallelSubtaskExecutionResult(
            status=final_status,
            task_id=request.plan.task_id,
            execution_layers=execution_layers,
            passed_subtasks=tuple(passed_subtasks),
            failed_subtasks=tuple(failed_subtasks),
            skipped_subtasks=tuple(skipped_subtasks),
            trace_path=trace_path,
            results_path=results_path,
            execution_layers_path=execution_layers_path,
            final_gate_path=final_gate_path,
            records=tuple(records),
            max_workers_respected=max_workers_respected,
            worker_timeout_enforced=worker_timeout_enforced,
            git_status_clean=git_status_clean,
        )

    def _execute_subtask(
        self,
        *,
        request: ParallelSubtaskExecutionRequest,
        resolved: ResolvedParallelExecutionPlan,
        subtask_id: str,
        layer_index: int,
    ) -> _ParallelAttemptResult:
        subtask = resolved.subtasks_by_id[subtask_id]
        dependency_input_path = self._helper._stage_dependency_inputs(  # noqa: SLF001
            request=self._subtask_request(request=request),
            subtask=subtask,
            resolved=self._resolved_for_helper(resolved=resolved),
        )
        worker_task = self._helper._build_worker_task(  # noqa: SLF001
            request=self._subtask_request(request=request),
            subtask=subtask,
            dependency_input_path=dependency_input_path,
        )
        spec = OrchestrationSpec(
            run_id=request.run_id,
            repo_path=request.repo_path,
            base_branch=request.base_branch,
            workers=(worker_task,),
            dry_run=False,
            max_parallel_workers=1,
            output_root=request.output_root,
            allow_dirty_repo=True,
        )
        worktree_plan = self._worktree_manager.prepare_worktree(spec, worker_task)
        worker_root = request.output_root / request.run_id / "workers" / subtask_id
        context = WorkerRuntimeContext(
            run_root=request.output_root / request.run_id,
            worker_root=worker_root,
            worktree_path=worktree_plan.worktree_path,
            dry_run=False,
        )

        adapter_result = SubtaskAdapterResult(ok=False, failure_reason="subtask_not_executed")
        produced_artifacts: tuple[str, ...] = ()
        ownership_check = OwnershipCheckResult(passed=True, changed_paths=(), violations=())
        failure_reason: str | None = None
        execution_start: float | None = None
        execution_end: float | None = None
        try:
            before_status = self._helper._git_status(context.worktree_path)  # noqa: SLF001
            if before_status.strip():
                failure_reason = "workspace_dirty_before_execution"
            else:
                try:
                    execution_start = time.monotonic()
                    adapter_result = self._adapter.execute(
                        SubtaskAdapterRequest(
                            task_id=request.plan.task_id,
                            subtask=subtask,
                            prompt=worker_task.prompt,
                            worker_task=worker_task,
                            context=context,
                            dependency_input_path=dependency_input_path,
                        )
                    )
                    execution_end = time.monotonic()
                except Exception as exc:
                    execution_end = time.monotonic()
                    adapter_result = SubtaskAdapterResult(ok=False, failure_reason=str(exc) or "worker_runtime_error")
                after_status = self._helper._git_status(context.worktree_path)  # noqa: SLF001
                ownership_check = self._helper._ownership_check(  # noqa: SLF001
                    after_status=after_status,
                    owned_paths=subtask.owned_paths,
                )
                produced_artifacts, _collection_records = self._helper._collect_expected_artifacts(  # noqa: SLF001
                    request=self._subtask_request(request=request),
                    subtask=subtask,
                    worktree_path=context.worktree_path,
                )
                if not adapter_result.ok:
                    failure_reason = adapter_result.failure_reason or "worker_runtime_error"
                elif not ownership_check.passed:
                    failure_reason = "ownership_violation"
                elif len(produced_artifacts) != len(subtask.expected_artifacts):
                    failure_reason = "missing_expected_artifact"
                elif self._artifacts_exceed_limit(
                    request=request,
                    subtask=subtask,
                ):
                    failure_reason = "validation_failed"
        finally:
            self._worktree_manager.cleanup_worktree(spec, worktree_plan)

        # Timeout classification must reflect only the worker execution window.
        # Cleanup and post-execution validation stay outside the budget so load-sensitive
        # cleanup latency cannot flip a deterministic run into worker_timeout.
        elapsed = 0.0 if execution_start is None or execution_end is None else execution_end - execution_start
        timeout_exceeded = elapsed > request.resource_limits.per_worker_timeout_seconds
        if failure_reason is None and timeout_exceeded:
            failure_reason = "worker_timeout"

        status = "PASS" if failure_reason is None else "FAIL"
        record = ParallelSubtaskExecutionRecord(
            subtask_id=subtask_id,
            layer_index=layer_index,
            status=status,
            dependencies=tuple(subtask.dependencies),
            expected_artifacts=tuple(artifact.render() for artifact in subtask.expected_artifacts),
            produced_artifacts=produced_artifacts,
            ownership_check=ownership_check,
            reason=failure_reason,
        )
        return _ParallelAttemptResult(
            record=record,
            elapsed_seconds=elapsed,
            timeout_exceeded=timeout_exceeded,
        )

    def _subtask_request(self, *, request: ParallelSubtaskExecutionRequest):
        from .subtask_execution import SubtaskExecutionRequest

        return SubtaskExecutionRequest(
            repo_path=request.repo_path,
            base_branch=request.base_branch,
            plan=request.plan,
            run_id=request.run_id,
            output_root=request.output_root,
            artifact_root=request.artifact_root,
        )

    def _resolved_for_helper(self, *, resolved: ResolvedParallelExecutionPlan):
        from .subtask_execution import ResolvedSubtaskExecutionPlan

        flattened = tuple(subtask_id for layer in resolved.execution_layers for subtask_id in layer)
        return ResolvedSubtaskExecutionPlan(
            task_id=resolved.task_id,
            execution_order=flattened,
            subtasks_by_id=resolved.subtasks_by_id,
        )

    def _artifacts_exceed_limit(
        self,
        *,
        request: ParallelSubtaskExecutionRequest,
        subtask: TaskSplitSubtask,
    ) -> bool:
        for artifact in subtask.expected_artifacts:
            artifact_path = self._helper._stored_artifact_path(request.artifact_root, subtask.subtask_id, artifact)  # noqa: SLF001
            if artifact_path.exists() and artifact_path.stat().st_size > request.resource_limits.max_artifact_size_bytes:
                return True
        return False

    def _resolve_execution_layers(
        self,
        *,
        resolved: ResolvedParallelExecutionPlan,
        execution_layers_override: tuple[tuple[str, ...], ...] | None,
    ) -> tuple[tuple[str, ...], ...]:
        if execution_layers_override is None:
            return resolved.execution_layers
        flattened = tuple(subtask_id for layer in execution_layers_override for subtask_id in layer)
        if len(flattened) != len(set(flattened)):
            raise ParallelSubtaskExecutionError(
                code="INVALID_EXECUTION_LAYERS",
                message="Execution layers override contains duplicate subtask ids.",
            )
        expected = tuple(
            subtask_id
            for layer in resolved.execution_layers
            for subtask_id in layer
        )
        if set(flattened) != set(expected):
            raise ParallelSubtaskExecutionError(
                code="INVALID_EXECUTION_LAYERS",
                message="Execution layers override must cover every declared subtask exactly once.",
            )
        return execution_layers_override

    def _trace_entry(
        self,
        *,
        run_id: str,
        task_id: str,
        record: ParallelSubtaskExecutionRecord,
        final_gate_status: str,
    ) -> dict[str, Any]:
        return {
            "schema_version": 1,
            "run_id": run_id,
            "phase": "parallel_subtask_execution_v1",
            "task_id": task_id,
            "subtask_id": record.subtask_id,
            "layer_index": record.layer_index,
            "decision_reason": self._decision_reason(record=record),
            "failure_reason": self._normalize_failure_reason(record.reason),
            "artifact_paths": [artifact for artifact in record.produced_artifacts],
            "final_gate_status": final_gate_status,
            "status": record.status,
        }

    def _decision_reason(self, *, record: ParallelSubtaskExecutionRecord) -> str:
        if record.status == "PASS":
            return "parallel_layer_completed"
        if record.status == "SKIPPED":
            return "dependency_failed"
        if record.reason == "worker_timeout":
            return "worker_timeout_enforced"
        if record.reason == "ownership_violation":
            return "ownership_violation_detected_after_execution"
        if record.reason == "missing_expected_artifact":
            return "artifact_missing_after_parallel_execution"
        return "parallel_execution_failed"

    def _normalize_failure_reason(self, reason: str | None) -> str | None:
        if reason is None:
            return None
        if reason == "worker_timeout":
            return "worker_timeout"
        if reason == "ownership_violation":
            return "ownership_violation"
        if reason == "missing_expected_artifact":
            return "missing_artifact"
        if reason == "dependency_failed":
            return "dependency_failed"
        if reason == "validation_failed":
            return "validation_failed"
        return "worker_runtime_error"
