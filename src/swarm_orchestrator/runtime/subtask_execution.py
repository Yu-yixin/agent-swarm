from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import shutil
from typing import Any, Protocol

from ..adapters.base import WorkerAdapter
from ..adapters.codex import CodexWorkerAdapter
from ..commands import run_command
from ..contracts import DeclaredPath, TaskSplitPlan, TaskSplitSubtask
from ..models import OrchestrationSpec, WorkerRuntimeContext, WorkerTask
from ..validation import ValidationFeedbackRouter, ValidationRunner
from ..worktree import WorktreeManager
from .yamlish import dump_yaml, parse_yaml_mapping


@dataclass(slots=True)
class SubtaskExecutionError(RuntimeError):
    code: str
    message: str

    def __post_init__(self) -> None:
        RuntimeError.__init__(self, self.message)


@dataclass(frozen=True, slots=True)
class ResolvedSubtaskExecutionPlan:
    task_id: str
    execution_order: tuple[str, ...]
    subtasks_by_id: dict[str, TaskSplitSubtask]


@dataclass(frozen=True, slots=True)
class SubtaskAdapterRequest:
    task_id: str
    subtask: TaskSplitSubtask
    prompt: str
    worker_task: WorkerTask
    context: WorkerRuntimeContext
    dependency_input_path: Path | None


@dataclass(frozen=True, slots=True)
class SubtaskAdapterResult:
    ok: bool
    failure_reason: str | None = None
    return_code: int | None = None
    validation_passed: bool = True


@dataclass(frozen=True, slots=True)
class OwnershipCheckResult:
    passed: bool
    changed_paths: tuple[str, ...]
    violations: tuple[str, ...]

    def as_mapping(self) -> dict[str, Any]:
        return {
            "passed": self.passed,
            "changed_paths": [path for path in self.changed_paths],
            "violations": [path for path in self.violations],
        }


@dataclass(frozen=True, slots=True)
class ArtifactCollectionRecord:
    subtask_id: str
    artifact_path: str
    source_path: str
    destination_path: str
    collected: bool

    def as_mapping(self) -> dict[str, Any]:
        return {
            "subtask_id": self.subtask_id,
            "artifact_path": self.artifact_path,
            "source_path": self.source_path,
            "destination_path": self.destination_path,
            "collected": self.collected,
        }


@dataclass(frozen=True, slots=True)
class IsolationTraceRecord:
    subtask_id: str
    workspace_path: str | None
    dependency_input_path: str | None
    decision_reason: str
    failure_reason: str | None
    artifact_paths: tuple[str, ...]
    preflight_supervisor_repo_clean: bool
    preflight_isolated_workspace_created: bool
    preflight_read_paths_available: bool
    missing_read_paths: tuple[str, ...]
    postflight_expected_artifacts_exist: bool
    postflight_changed_files_within_owned_paths: bool
    postflight_artifacts_collected_to_supervisor: bool
    postflight_workspace_cleaned_or_recorded: bool
    postflight_supervisor_workspace_not_polluted: bool

    def as_mapping(self, *, run_id: str, task_id: str, final_gate_status: str) -> dict[str, Any]:
        return {
            "schema_version": 1,
            "run_id": run_id,
            "phase": "subtask_isolation_v1",
            "task_id": task_id,
            "subtask_id": self.subtask_id,
            "decision_reason": self.decision_reason,
            "failure_reason": self.failure_reason,
            "artifact_paths": [path for path in self.artifact_paths],
            "final_gate_status": final_gate_status,
            "workspace_path": self.workspace_path,
            "dependency_input_path": self.dependency_input_path,
            "preflight": {
                "supervisor_repo_clean": self.preflight_supervisor_repo_clean,
                "isolated_workspace_created": self.preflight_isolated_workspace_created,
                "read_paths_available": self.preflight_read_paths_available,
                "missing_read_paths": [path for path in self.missing_read_paths],
            },
            "postflight": {
                "expected_artifacts_exist": self.postflight_expected_artifacts_exist,
                "changed_files_within_owned_paths": self.postflight_changed_files_within_owned_paths,
                "artifacts_collected_to_supervisor": self.postflight_artifacts_collected_to_supervisor,
                "workspace_cleaned_or_recorded": self.postflight_workspace_cleaned_or_recorded,
                "supervisor_workspace_not_polluted": self.postflight_supervisor_workspace_not_polluted,
            },
        }


@dataclass(frozen=True, slots=True)
class SubtaskExecutionRecord:
    subtask_id: str
    status: str
    dependencies: tuple[str, ...]
    expected_artifacts: tuple[str, ...]
    produced_artifacts: tuple[str, ...]
    ownership_check: OwnershipCheckResult
    started_step: int
    finished_step: int
    reason: str | None = None

    def as_trace_mapping(self) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "subtask_id": self.subtask_id,
            "status": self.status,
            "dependencies": [item for item in self.dependencies],
            "expected_artifacts": [item for item in self.expected_artifacts],
            "produced_artifacts": [item for item in self.produced_artifacts],
            "ownership_check": self.ownership_check.as_mapping(),
            "started_step": self.started_step,
            "finished_step": self.finished_step,
        }
        if self.reason is not None:
            payload["reason"] = self.reason
        return payload

    def as_results_mapping(self) -> dict[str, Any]:
        payload = self.as_trace_mapping()
        if self.reason is None:
            payload.pop("reason", None)
        return payload


@dataclass(frozen=True, slots=True)
class SubtaskExecutionRequest:
    repo_path: Path
    base_branch: str
    plan: TaskSplitPlan
    run_id: str
    output_root: Path
    artifact_root: Path


@dataclass(frozen=True, slots=True)
class SubtaskExecutionResult:
    status: str
    task_id: str
    execution_order: tuple[str, ...]
    passed_subtasks: tuple[str, ...]
    failed_subtasks: tuple[str, ...]
    skipped_subtasks: tuple[str, ...]
    ownership_clean: bool
    expected_artifacts_complete: bool
    git_status_clean: bool
    trace_path: Path
    results_path: Path
    isolation_trace_path: Path
    artifact_collection_path: Path
    final_gate_path: Path
    isolated_workspaces_verified: bool
    artifacts_collected_to_supervisor: bool
    workspace_cleanup_verified: bool
    supervisor_workspace_not_polluted: bool
    records: tuple[SubtaskExecutionRecord, ...]
    isolation_records: tuple[IsolationTraceRecord, ...]
    artifact_collection_records: tuple[ArtifactCollectionRecord, ...]


class SubtaskExecutionAdapter(Protocol):
    def execute(self, request: SubtaskAdapterRequest) -> SubtaskAdapterResult:
        ...


class WorkerPathSubtaskAdapter:
    def __init__(
        self,
        *,
        worker_adapter: WorkerAdapter | None = None,
        validation_runner: ValidationRunner | None = None,
        feedback_router: ValidationFeedbackRouter | None = None,
    ) -> None:
        self._worker_adapter = worker_adapter or CodexWorkerAdapter()
        self._validation_runner = validation_runner or ValidationRunner()
        self._feedback_router = feedback_router or ValidationFeedbackRouter()

    def execute(self, request: SubtaskAdapterRequest) -> SubtaskAdapterResult:
        launch = self._worker_adapter.prepare_launch(request.worker_task, request.context)
        launch = self._worker_adapter.launch(request.worker_task, request.context, launch)
        if launch.return_code not in (None, 0):
            return SubtaskAdapterResult(
                ok=False,
                failure_reason=f"Worker launch exited with code {launch.return_code}.",
                return_code=launch.return_code,
                validation_passed=False,
            )

        validation_result = self._validation_runner.run(request.worker_task, request.context)
        self._feedback_router.route(
            task=request.worker_task,
            context=request.context,
            validation_result=validation_result,
        )
        if not validation_result.passed:
            return SubtaskAdapterResult(
                ok=False,
                failure_reason="Worker validation commands failed.",
                return_code=launch.return_code,
                validation_passed=False,
            )
        return SubtaskAdapterResult(ok=True, return_code=launch.return_code, validation_passed=True)


class SubtaskExecutionPlanner:
    def resolve(self, plan: TaskSplitPlan) -> ResolvedSubtaskExecutionPlan:
        try:
            if plan.schema_version != 1:
                raise ValueError("schema_version must be 1")
        except AttributeError as exc:
            raise SubtaskExecutionError(
                code="INVALID_SPLIT_PLAN_SCHEMA",
                message="Split plan is missing required fields.",
            ) from exc

        subtasks_by_id: dict[str, TaskSplitSubtask] = {}
        declared_order: dict[str, int] = {}
        dependency_map: dict[str, tuple[str, ...]] = {}

        for index, subtask in enumerate(plan.subtasks):
            subtask_id = subtask.subtask_id
            if subtask_id in subtasks_by_id:
                raise SubtaskExecutionError(
                    code="DUPLICATE_SUBTASK_ID",
                    message=f"Duplicate subtask id declared: {subtask_id}",
                )
            subtasks_by_id[subtask_id] = subtask
            declared_order[subtask_id] = index
            dependency_map[subtask_id] = tuple(subtask.dependencies)

        for subtask_id, dependencies in dependency_map.items():
            for dependency_id in dependencies:
                if dependency_id not in subtasks_by_id:
                    raise SubtaskExecutionError(
                        code="MISSING_DEPENDENCY",
                        message=f"Subtask {subtask_id} depends on unknown subtask {dependency_id}.",
                    )

        remaining_dependencies = {
            subtask_id: set(dependencies) for subtask_id, dependencies in dependency_map.items()
        }
        remaining_subtasks = set(subtasks_by_id)
        execution_order: list[str] = []

        while remaining_subtasks:
            ready = sorted(
                (subtask_id for subtask_id in remaining_subtasks if not remaining_dependencies[subtask_id]),
                key=lambda subtask_id: declared_order[subtask_id],
            )
            if not ready:
                cycle_members = sorted(remaining_subtasks, key=lambda subtask_id: declared_order[subtask_id])
                raise SubtaskExecutionError(
                    code="DEPENDENCY_CYCLE_DETECTED",
                    message="Split plan contains a dependency cycle: " + ", ".join(cycle_members),
                )
            for subtask_id in ready:
                execution_order.append(subtask_id)
                remaining_subtasks.remove(subtask_id)
            for dependency_ids in remaining_dependencies.values():
                dependency_ids.difference_update(ready)

        return ResolvedSubtaskExecutionPlan(
            task_id=plan.task_id,
            execution_order=tuple(execution_order),
            subtasks_by_id=subtasks_by_id,
        )


class SubtaskExecutionRunner:
    def __init__(
        self,
        *,
        adapter: SubtaskExecutionAdapter | None = None,
        planner: SubtaskExecutionPlanner | None = None,
        worktree_manager: WorktreeManager | None = None,
    ) -> None:
        self._adapter = adapter or WorkerPathSubtaskAdapter()
        self._planner = planner or SubtaskExecutionPlanner()
        self._worktree_manager = worktree_manager or WorktreeManager()

    def run(self, request: SubtaskExecutionRequest) -> SubtaskExecutionResult:
        resolved = self._planner.resolve(request.plan)
        run_root = request.output_root / request.run_id
        supervisor_root = request.artifact_root / "supervisor"
        self._prepare_execution_paths(run_root=run_root, artifact_root=request.artifact_root, supervisor_root=supervisor_root)
        run_root.mkdir(parents=True, exist_ok=True)
        supervisor_root.mkdir(parents=True, exist_ok=True)

        records: list[SubtaskExecutionRecord] = []
        isolation_records: list[IsolationTraceRecord] = []
        artifact_collection_records: list[ArtifactCollectionRecord] = []
        passed_subtasks: list[str] = []
        failed_subtasks: list[str] = []
        skipped_subtasks: list[str] = []
        ownership_clean = True
        expected_artifacts_complete = True
        isolated_workspaces_verified = True
        artifacts_collected_to_supervisor = True
        workspace_cleanup_verified = True
        supervisor_workspace_not_polluted = True
        failed_subtask_id: str | None = None
        step = 0

        for subtask_id in resolved.execution_order:
            subtask = resolved.subtasks_by_id[subtask_id]
            if failed_subtask_id is not None:
                step += 1
                record = SubtaskExecutionRecord(
                    subtask_id=subtask_id,
                    status="SKIPPED",
                    dependencies=tuple(subtask.dependencies),
                    expected_artifacts=tuple(artifact.render() for artifact in subtask.expected_artifacts),
                    produced_artifacts=(),
                    ownership_check=OwnershipCheckResult(passed=True, changed_paths=(), violations=()),
                    started_step=step,
                    finished_step=step,
                    reason=f"skipped_after_failure:{failed_subtask_id}",
                )
                records.append(record)
                isolation_records.append(
                    IsolationTraceRecord(
                        subtask_id=subtask_id,
                        workspace_path=None,
                        dependency_input_path=None,
                        decision_reason="blocked_by_failed_dependency",
                        failure_reason="dependency_failed",
                        artifact_paths=tuple(artifact.render() for artifact in subtask.expected_artifacts),
                        preflight_supervisor_repo_clean=True,
                        preflight_isolated_workspace_created=False,
                        preflight_read_paths_available=False,
                        missing_read_paths=(),
                        postflight_expected_artifacts_exist=False,
                        postflight_changed_files_within_owned_paths=True,
                        postflight_artifacts_collected_to_supervisor=False,
                        postflight_workspace_cleaned_or_recorded=True,
                        postflight_supervisor_workspace_not_polluted=True,
                    )
                )
                skipped_subtasks.append(subtask_id)
                continue

            step += 1
            started_step = step
            preflight_supervisor_repo_clean = self._git_status(request.repo_path).strip() == ""
            workspace_path: str | None = None
            dependency_input_path: Path | None = None
            preflight_isolated_workspace_created = False
            preflight_read_paths_available = False
            missing_read_paths: tuple[str, ...] = ()
            postflight_expected_artifacts_exist = False
            postflight_changed_files_within_owned_paths = True
            postflight_artifacts_collected_to_supervisor = False
            postflight_workspace_cleaned_or_recorded = True
            postflight_supervisor_workspace_not_polluted = True
            worktree_plan = None
            spec = None
            try:
                if not preflight_supervisor_repo_clean:
                    raise SubtaskExecutionError(
                        code="SUPERVISOR_WORKSPACE_POLLUTED",
                        message="Supervisor workspace must stay clean before each subtask.",
                    )
                dependency_input_path = self._stage_dependency_inputs(request=request, subtask=subtask, resolved=resolved)
            except SubtaskExecutionError as error:
                step += 1
                record = SubtaskExecutionRecord(
                    subtask_id=subtask_id,
                    status="FAIL",
                    dependencies=tuple(subtask.dependencies),
                    expected_artifacts=tuple(artifact.render() for artifact in subtask.expected_artifacts),
                    produced_artifacts=(),
                    ownership_check=OwnershipCheckResult(passed=True, changed_paths=(), violations=()),
                    started_step=started_step,
                    finished_step=step,
                    reason=error.code.lower(),
                )
                records.append(record)
                isolation_records.append(
                    IsolationTraceRecord(
                        subtask_id=subtask_id,
                        workspace_path=workspace_path,
                        dependency_input_path=(
                            self._relative_dependency_input_path(subtask_id=subtask.subtask_id)
                            if dependency_input_path is not None
                            else None
                        ),
                        decision_reason="preflight_failed",
                        failure_reason=error.code.lower(),
                        artifact_paths=tuple(artifact.render() for artifact in subtask.expected_artifacts),
                        preflight_supervisor_repo_clean=preflight_supervisor_repo_clean,
                        preflight_isolated_workspace_created=preflight_isolated_workspace_created,
                        preflight_read_paths_available=preflight_read_paths_available,
                        missing_read_paths=missing_read_paths,
                        postflight_expected_artifacts_exist=postflight_expected_artifacts_exist,
                        postflight_changed_files_within_owned_paths=postflight_changed_files_within_owned_paths,
                        postflight_artifacts_collected_to_supervisor=postflight_artifacts_collected_to_supervisor,
                        postflight_workspace_cleaned_or_recorded=postflight_workspace_cleaned_or_recorded,
                        postflight_supervisor_workspace_not_polluted=postflight_supervisor_workspace_not_polluted,
                    )
                )
                failed_subtasks.append(subtask_id)
                expected_artifacts_complete = False
                artifacts_collected_to_supervisor = False
                if error.code.lower() == "supervisor_workspace_polluted":
                    supervisor_workspace_not_polluted = False
                failed_subtask_id = subtask_id
                continue
            worker_task = self._build_worker_task(request=request, subtask=subtask, dependency_input_path=dependency_input_path)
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
            adapter_result = SubtaskAdapterResult(ok=False, failure_reason="subtask_not_executed")
            before_status = ""
            after_status = ""
            produced_artifacts: tuple[str, ...] = ()
            collection_records: tuple[ArtifactCollectionRecord, ...] = ()
            ownership_check = OwnershipCheckResult(passed=True, changed_paths=(), violations=())
            failure_reason: str | None = None

            try:
                worktree_plan = self._worktree_manager.prepare_worktree(spec, worker_task)
                workspace_path = self._relative_workspace_path(run_id=request.run_id, subtask_id=subtask.subtask_id)
                preflight_isolated_workspace_created = worktree_plan.worktree_path.exists()
                worker_root = run_root / "workers" / subtask.subtask_id
                context = WorkerRuntimeContext(
                    run_root=run_root,
                    worker_root=worker_root,
                    worktree_path=worktree_plan.worktree_path,
                    dry_run=False,
                )
                preflight_read_paths_available, missing_read_paths = self._read_paths_available(
                    worktree_path=context.worktree_path,
                    read_paths=subtask.read_paths,
                )
                if not preflight_read_paths_available:
                    failure_reason = "read_path_missing"
                else:
                    before_status = self._git_status(context.worktree_path)
                    if before_status.strip():
                        failure_reason = "workspace_dirty_before_execution"
                    else:
                        try:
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
                        except Exception as exc:
                            adapter_result = SubtaskAdapterResult(
                                ok=False,
                                failure_reason=str(exc) or "subtask_adapter_failed",
                            )
                        after_status = self._git_status(context.worktree_path)
                        ownership_check = self._ownership_check(after_status=after_status, owned_paths=subtask.owned_paths)
                        postflight_changed_files_within_owned_paths = ownership_check.passed
                        produced_artifacts, collection_records = self._collect_expected_artifacts(
                            request=request,
                            subtask=subtask,
                            worktree_path=context.worktree_path,
                        )
                        artifact_collection_records.extend(collection_records)
                        postflight_expected_artifacts_exist = len(produced_artifacts) == len(subtask.expected_artifacts)
                        postflight_artifacts_collected_to_supervisor = (
                            postflight_expected_artifacts_exist
                            and all(record.collected for record in collection_records)
                        )
                        if not adapter_result.ok:
                            failure_reason = adapter_result.failure_reason or "subtask_adapter_failed"
                        elif not ownership_check.passed:
                            failure_reason = "ownership_violation"
                        elif not postflight_expected_artifacts_exist:
                            failure_reason = "missing_expected_artifact"
            finally:
                if spec is not None and worktree_plan is not None:
                    self._worktree_manager.cleanup_worktree(spec, worktree_plan)
                    postflight_workspace_cleaned_or_recorded = self._workspace_cleaned(
                        repo_path=request.repo_path,
                        worktree_path=worktree_plan.worktree_path,
                        branch_name=worktree_plan.branch_name,
                    )
                    postflight_supervisor_workspace_not_polluted = self._git_status(request.repo_path).strip() == ""

            step += 1
            finished_step = step
            if failure_reason is None and not postflight_workspace_cleaned_or_recorded:
                failure_reason = "workspace_cleanup_failed"
            if failure_reason is None and not postflight_supervisor_workspace_not_polluted:
                failure_reason = "supervisor_workspace_polluted"
            status = "PASS" if failure_reason is None else "FAIL"
            record = SubtaskExecutionRecord(
                subtask_id=subtask_id,
                status=status,
                dependencies=tuple(subtask.dependencies),
                expected_artifacts=tuple(artifact.render() for artifact in subtask.expected_artifacts),
                produced_artifacts=produced_artifacts,
                ownership_check=ownership_check,
                started_step=started_step,
                finished_step=finished_step,
                reason=failure_reason,
            )
            records.append(record)
            isolation_records.append(
                IsolationTraceRecord(
                    subtask_id=subtask_id,
                    workspace_path=workspace_path,
                    dependency_input_path=(
                        self._relative_dependency_input_path(subtask_id=subtask.subtask_id)
                        if dependency_input_path is not None
                        else None
                    ),
                    decision_reason=self._isolation_decision_reason(status=status, failure_reason=failure_reason),
                    failure_reason=failure_reason,
                    artifact_paths=tuple(record.produced_artifacts),
                    preflight_supervisor_repo_clean=preflight_supervisor_repo_clean,
                    preflight_isolated_workspace_created=preflight_isolated_workspace_created,
                    preflight_read_paths_available=preflight_read_paths_available,
                    missing_read_paths=missing_read_paths,
                    postflight_expected_artifacts_exist=postflight_expected_artifacts_exist,
                    postflight_changed_files_within_owned_paths=postflight_changed_files_within_owned_paths,
                    postflight_artifacts_collected_to_supervisor=postflight_artifacts_collected_to_supervisor,
                    postflight_workspace_cleaned_or_recorded=postflight_workspace_cleaned_or_recorded,
                    postflight_supervisor_workspace_not_polluted=postflight_supervisor_workspace_not_polluted,
                )
            )

            if status == "PASS":
                passed_subtasks.append(subtask_id)
            else:
                failed_subtasks.append(subtask_id)
                ownership_clean = ownership_clean and ownership_check.passed
                expected_artifacts_complete = expected_artifacts_complete and postflight_expected_artifacts_exist
                isolated_workspaces_verified = isolated_workspaces_verified and preflight_isolated_workspace_created
                artifacts_collected_to_supervisor = (
                    artifacts_collected_to_supervisor and postflight_artifacts_collected_to_supervisor
                )
                workspace_cleanup_verified = (
                    workspace_cleanup_verified and postflight_workspace_cleaned_or_recorded
                )
                supervisor_workspace_not_polluted = (
                    supervisor_workspace_not_polluted and postflight_supervisor_workspace_not_polluted
                )
                failed_subtask_id = subtask_id
                continue

            ownership_clean = ownership_clean and ownership_check.passed
            expected_artifacts_complete = expected_artifacts_complete and postflight_expected_artifacts_exist
            isolated_workspaces_verified = isolated_workspaces_verified and preflight_isolated_workspace_created
            artifacts_collected_to_supervisor = (
                artifacts_collected_to_supervisor and postflight_artifacts_collected_to_supervisor
            )
            workspace_cleanup_verified = workspace_cleanup_verified and postflight_workspace_cleaned_or_recorded
            supervisor_workspace_not_polluted = (
                supervisor_workspace_not_polluted and postflight_supervisor_workspace_not_polluted
            )

        trace_payload = {
            "subtask_execution_trace": {
                "schema_version": 1,
                "task_id": request.plan.task_id,
                "execution_order": [record.as_trace_mapping() for record in records],
            }
        }
        results_payload = {
            "subtask_results": {
                "schema_version": 1,
                "task_id": request.plan.task_id,
                "subtasks": [record.as_results_mapping() for record in records],
            }
        }
        isolation_trace_payload = {
            "isolation_trace": {
                "schema_version": 1,
                "run_id": request.run_id,
                "phase": "subtask_isolation_v1",
                "task_id": request.plan.task_id,
                "entries": [],
            }
        }
        artifact_collection_payload = {
            "artifact_collection": {
                "schema_version": 1,
                "run_id": request.run_id,
                "phase": "subtask_isolation_v1",
                "task_id": request.plan.task_id,
                "entries": [],
            }
        }
        git_status_output = self._git_status(request.repo_path)
        git_status_clean = git_status_output.strip() == ""
        final_status = (
            "ACCEPT"
            if (
                not failed_subtasks
                and ownership_clean
                and expected_artifacts_complete
                and git_status_clean
                and isolated_workspaces_verified
                and artifacts_collected_to_supervisor
                and workspace_cleanup_verified
                and supervisor_workspace_not_polluted
            )
            else "REJECT"
        )
        isolation_trace_payload["isolation_trace"]["entries"] = [
            record.as_mapping(
                run_id=request.run_id,
                task_id=request.plan.task_id,
                final_gate_status=final_status,
            )
            for record in isolation_records
        ]
        artifact_collection_payload["artifact_collection"]["entries"] = [
            record.as_mapping() for record in artifact_collection_records
        ]
        skipped_subtasks.extend(
            record.subtask_id for record in records if record.status == "SKIPPED" and record.subtask_id not in skipped_subtasks
        )
        final_gate_payload = {
            "final_gate": {
                "schema_version": 1,
                "run_id": request.run_id,
                "phase": "subtask_isolation_v1",
                "status": final_status,
                "task_id": request.plan.task_id,
                "passed_subtasks": [item for item in passed_subtasks],
                "failed_subtasks": [item for item in failed_subtasks],
                "skipped_subtasks": [item for item in skipped_subtasks],
                "ownership_clean": ownership_clean,
                "expected_artifacts_complete": expected_artifacts_complete,
                "git_status_clean": git_status_clean,
                "isolated_workspaces_verified": isolated_workspaces_verified,
                "artifacts_collected_to_supervisor": artifacts_collected_to_supervisor,
                "workspace_cleanup_verified": workspace_cleanup_verified,
                "supervisor_workspace_not_polluted": supervisor_workspace_not_polluted,
            }
        }

        trace_path = supervisor_root / "subtask_execution_trace.yaml"
        results_path = supervisor_root / "subtask_results.yaml"
        isolation_trace_path = supervisor_root / "isolation_trace.yaml"
        artifact_collection_path = supervisor_root / "artifact_collection.yaml"
        final_gate_path = supervisor_root / "final_gate.yaml"
        trace_path.write_text(dump_yaml(trace_payload), encoding="utf-8")
        results_path.write_text(dump_yaml(results_payload), encoding="utf-8")
        isolation_trace_path.write_text(dump_yaml(isolation_trace_payload), encoding="utf-8")
        artifact_collection_path.write_text(dump_yaml(artifact_collection_payload), encoding="utf-8")
        final_gate_path.write_text(dump_yaml(final_gate_payload), encoding="utf-8")

        return SubtaskExecutionResult(
            status=final_status,
            task_id=request.plan.task_id,
            execution_order=resolved.execution_order,
            passed_subtasks=tuple(passed_subtasks),
            failed_subtasks=tuple(failed_subtasks),
            skipped_subtasks=tuple(skipped_subtasks),
            ownership_clean=ownership_clean,
            expected_artifacts_complete=expected_artifacts_complete,
            git_status_clean=git_status_clean,
            trace_path=trace_path,
            results_path=results_path,
            isolation_trace_path=isolation_trace_path,
            artifact_collection_path=artifact_collection_path,
            final_gate_path=final_gate_path,
            isolated_workspaces_verified=isolated_workspaces_verified,
            artifacts_collected_to_supervisor=artifacts_collected_to_supervisor,
            workspace_cleanup_verified=workspace_cleanup_verified,
            supervisor_workspace_not_polluted=supervisor_workspace_not_polluted,
            records=tuple(records),
            isolation_records=tuple(isolation_records),
            artifact_collection_records=tuple(artifact_collection_records),
        )

    def _stage_dependency_inputs(
        self,
        *,
        request: SubtaskExecutionRequest,
        subtask: TaskSplitSubtask,
        resolved: ResolvedSubtaskExecutionPlan,
    ) -> Path | None:
        if not subtask.dependencies:
            return None

        dependency_root = request.artifact_root / "dependency-inputs" / subtask.subtask_id
        if dependency_root.exists():
            shutil.rmtree(dependency_root)
        dependency_root.mkdir(parents=True, exist_ok=True)

        for dependency_id in subtask.dependencies:
            dependency_subtask = resolved.subtasks_by_id[dependency_id]
            for artifact in dependency_subtask.expected_artifacts:
                source = self._stored_artifact_path(request.artifact_root, dependency_id, artifact)
                if not source.exists():
                    raise SubtaskExecutionError(
                        code="DEPENDENCY_ARTIFACT_MISSING",
                        message=(
                            f"Dependency artifact {artifact.render()} from {dependency_id} is not available "
                            f"for dependent subtask {subtask.subtask_id}."
                        ),
                    )
                destination = dependency_root / dependency_id / artifact.normalized
                destination.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(source, destination)
        return dependency_root

    def _build_worker_task(
        self,
        *,
        request: SubtaskExecutionRequest,
        subtask: TaskSplitSubtask,
        dependency_input_path: Path | None,
    ) -> WorkerTask:
        return WorkerTask(
            task_id=subtask.subtask_id,
            title=subtask.goal,
            prompt=self._render_prompt(
                task_id=request.plan.task_id,
                subtask=subtask,
                dependency_input_path=dependency_input_path,
            ),
            target_paths=tuple(path.render() for path in subtask.owned_paths),
            validation_commands=(),
            depends_on=tuple(subtask.dependencies),
            adapter="codex",
            metadata={"expected_artifacts": [path.render() for path in subtask.expected_artifacts]},
        )

    def _render_prompt(
        self,
        *,
        task_id: str,
        subtask: TaskSplitSubtask,
        dependency_input_path: Path | None,
    ) -> str:
        dependency_lines: list[str] = []
        if dependency_input_path is not None:
            dependency_lines.extend(
                (
                    "dependency_inputs:",
                    f"  root: {dependency_input_path}",
                )
            )
        payload = {
            "subtask_prompt": {
                "task_id": task_id,
                "subtask_id": subtask.subtask_id,
                "goal": subtask.goal,
                "owned_paths": [path.render() for path in subtask.owned_paths],
                "read_paths": [path.render() for path in subtask.read_paths],
                "expected_artifacts": [path.render() for path in subtask.expected_artifacts],
                "acceptance": [item.text for item in subtask.acceptance],
                "constraints": [
                    "Only modify owned_paths",
                    "Do not modify files outside owned_paths",
                    "Write declared expected_artifacts",
                ],
            }
        }
        prompt = dump_yaml(payload).rstrip()
        if dependency_lines:
            prompt = "\n".join((prompt, "", *dependency_lines))
        return prompt + "\n"

    def _collect_expected_artifacts(
        self,
        *,
        request: SubtaskExecutionRequest,
        subtask: TaskSplitSubtask,
        worktree_path: Path,
    ) -> tuple[tuple[str, ...], tuple[ArtifactCollectionRecord, ...]]:
        produced: list[str] = []
        collection_records: list[ArtifactCollectionRecord] = []
        for artifact in subtask.expected_artifacts:
            source = worktree_path / artifact.normalized
            destination = self._stored_artifact_path(request.artifact_root, subtask.subtask_id, artifact)
            if not source.exists():
                collection_records.append(
                    ArtifactCollectionRecord(
                        subtask_id=subtask.subtask_id,
                        artifact_path=artifact.render(),
                        source_path=self._relative_artifact_source_path(
                            run_id=request.run_id,
                            subtask_id=subtask.subtask_id,
                            artifact=artifact,
                        ),
                        destination_path=self._relative_artifact_destination_path(
                            subtask_id=subtask.subtask_id,
                            artifact=artifact,
                        ),
                        collected=False,
                    )
                )
                continue
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, destination)
            produced.append(artifact.render())
            collection_records.append(
                ArtifactCollectionRecord(
                    subtask_id=subtask.subtask_id,
                    artifact_path=artifact.render(),
                    source_path=self._relative_artifact_source_path(
                        run_id=request.run_id,
                        subtask_id=subtask.subtask_id,
                        artifact=artifact,
                    ),
                    destination_path=self._relative_artifact_destination_path(
                        subtask_id=subtask.subtask_id,
                        artifact=artifact,
                    ),
                    collected=True,
                )
            )
        return tuple(produced), tuple(collection_records)

    def _ownership_check(
        self,
        *,
        after_status: str,
        owned_paths: tuple[DeclaredPath, ...],
    ) -> OwnershipCheckResult:
        changed_paths = tuple(self._status_paths(after_status))
        violations = tuple(
            path
            for path in changed_paths
            if not any(owned_path.contains(DeclaredPath.from_raw(path)) for owned_path in owned_paths)
        )
        return OwnershipCheckResult(
            passed=not violations,
            changed_paths=changed_paths,
            violations=violations,
        )

    def _status_paths(self, status_output: str) -> list[str]:
        paths: list[str] = []
        for line in status_output.splitlines():
            if not line.strip():
                continue
            path_text = line[3:].strip()
            if " -> " in path_text:
                path_text = path_text.split(" -> ", 1)[1].strip()
            if path_text:
                paths.append(path_text)
        return sorted(paths)

    def _git_status(self, path: Path) -> str:
        result = run_command(["git", "-C", path, "status", "--short", "--untracked-files=all"])
        if result.return_code != 0:
            raise SubtaskExecutionError(
                code="GIT_STATUS_FAILED",
                message=result.stderr.strip() or f"Unable to read git status for {path}.",
            )
        return result.stdout

    def _stored_artifact_path(self, artifact_root: Path, subtask_id: str, artifact: DeclaredPath) -> Path:
        return artifact_root / "subtasks" / subtask_id / artifact.normalized

    def _prepare_execution_paths(self, *, run_root: Path, artifact_root: Path, supervisor_root: Path) -> None:
        if run_root.exists():
            shutil.rmtree(run_root)
        for path in (
            artifact_root / "subtasks",
            artifact_root / "dependency-inputs",
        ):
            if path.exists():
                shutil.rmtree(path)
        for filename in (
            "subtask_execution_trace.yaml",
            "subtask_results.yaml",
            "isolation_trace.yaml",
            "artifact_collection.yaml",
            "final_gate.yaml",
        ):
            target = supervisor_root / filename
            if target.exists():
                target.unlink()

    def _read_paths_available(
        self,
        *,
        worktree_path: Path,
        read_paths: tuple[DeclaredPath, ...],
    ) -> tuple[bool, tuple[str, ...]]:
        if not worktree_path.exists():
            return False, tuple(path.render() for path in read_paths)
        return True, ()

    def _workspace_cleaned(self, *, repo_path: Path, worktree_path: Path, branch_name: str) -> bool:
        return (
            not worktree_path.exists()
            and not self._branch_exists(repo_path=repo_path, branch_name=branch_name)
            and not self._worktree_registered(repo_path=repo_path, worktree_path=worktree_path)
        )

    def _branch_exists(self, *, repo_path: Path, branch_name: str) -> bool:
        result = run_command(["git", "-C", repo_path, "show-ref", "--verify", f"refs/heads/{branch_name}"])
        return result.return_code == 0

    def _worktree_registered(self, *, repo_path: Path, worktree_path: Path) -> bool:
        result = run_command(["git", "-C", repo_path, "worktree", "list", "--porcelain"])
        if result.return_code != 0:
            raise SubtaskExecutionError(
                code="GIT_WORKTREE_LIST_FAILED",
                message=result.stderr.strip() or f"Unable to inspect worktree list for {repo_path}.",
            )
        expected = str(worktree_path.resolve())
        for line in result.stdout.splitlines():
            if line.startswith("worktree "):
                if line.split(" ", 1)[1].strip() == expected:
                    return True
        return False

    def _isolation_decision_reason(self, *, status: str, failure_reason: str | None) -> str:
        if status == "PASS":
            return "isolated_workspace_completed"
        if failure_reason == "ownership_violation":
            return "ownership_violation_detected_inside_isolated_workspace"
        if failure_reason == "missing_expected_artifact":
            return "artifact_missing_during_collection"
        if failure_reason == "workspace_cleanup_failed":
            return "isolated_workspace_cleanup_failed"
        if failure_reason == "supervisor_workspace_polluted":
            return "supervisor_workspace_polluted"
        if failure_reason == "read_path_missing":
            return "isolated_workspace_missing_read_paths"
        return "isolated_workspace_failed"

    def _relative_workspace_path(self, *, run_id: str, subtask_id: str) -> str:
        return f"{run_id}/worktrees/{subtask_id}"

    def _relative_dependency_input_path(self, *, subtask_id: str) -> str:
        return f"dependency-inputs/{subtask_id}"

    def _relative_artifact_source_path(self, *, run_id: str, subtask_id: str, artifact: DeclaredPath) -> str:
        return f"{run_id}/worktrees/{subtask_id}/{artifact.normalized}"

    def _relative_artifact_destination_path(self, *, subtask_id: str, artifact: DeclaredPath) -> str:
        return f"subtasks/{subtask_id}/{artifact.normalized}"


def load_task_split_plan(path: Path) -> TaskSplitPlan:
    return TaskSplitPlan.from_mapping(parse_yaml_mapping(path.read_text(encoding="utf-8")))
