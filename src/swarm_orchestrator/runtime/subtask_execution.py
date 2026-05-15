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
    final_gate_path: Path
    records: tuple[SubtaskExecutionRecord, ...]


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
        run_root.mkdir(parents=True, exist_ok=True)
        supervisor_root.mkdir(parents=True, exist_ok=True)

        records: list[SubtaskExecutionRecord] = []
        passed_subtasks: list[str] = []
        failed_subtasks: list[str] = []
        skipped_subtasks: list[str] = []
        ownership_clean = True
        expected_artifacts_complete = True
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
                skipped_subtasks.append(subtask_id)
                continue

            step += 1
            started_step = step
            try:
                dependency_input_path = self._stage_dependency_inputs(
                    request=request,
                    subtask=subtask,
                    resolved=resolved,
                )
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
                failed_subtasks.append(subtask_id)
                expected_artifacts_complete = False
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
            worktree_plan = self._worktree_manager.prepare_worktree(spec, worker_task)
            worker_root = run_root / "workers" / subtask.subtask_id
            context = WorkerRuntimeContext(
                run_root=run_root,
                worker_root=worker_root,
                worktree_path=worktree_plan.worktree_path,
                dry_run=False,
            )

            adapter_result = SubtaskAdapterResult(ok=False, failure_reason="subtask_not_executed")
            before_status = ""
            after_status = ""
            produced_artifacts: tuple[str, ...] = ()
            ownership_check = OwnershipCheckResult(passed=True, changed_paths=(), violations=())
            failure_reason: str | None = None

            try:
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
                        adapter_result = SubtaskAdapterResult(ok=False, failure_reason=str(exc) or "subtask_adapter_failed")
                    after_status = self._git_status(context.worktree_path)
                    ownership_check = self._ownership_check(after_status=after_status, owned_paths=subtask.owned_paths)
                    produced_artifacts = self._collect_expected_artifacts(
                        request=request,
                        subtask=subtask,
                        worktree_path=context.worktree_path,
                    )
                    missing_artifacts = sorted(
                        artifact.render()
                        for artifact in subtask.expected_artifacts
                        if artifact.render() not in produced_artifacts
                    )
                    if not adapter_result.ok:
                        failure_reason = adapter_result.failure_reason or "subtask_adapter_failed"
                    elif not ownership_check.passed:
                        failure_reason = "ownership_violation"
                    elif missing_artifacts:
                        failure_reason = "missing_expected_artifact"
            finally:
                self._worktree_manager.cleanup_worktree(spec, worktree_plan)

            step += 1
            finished_step = step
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

            if status == "PASS":
                passed_subtasks.append(subtask_id)
            else:
                failed_subtasks.append(subtask_id)
                ownership_clean = ownership_clean and ownership_check.passed
                expected_artifacts_complete = expected_artifacts_complete and (
                    len(produced_artifacts) == len(subtask.expected_artifacts)
                )
                failed_subtask_id = subtask_id
                continue

            ownership_clean = ownership_clean and ownership_check.passed
            expected_artifacts_complete = expected_artifacts_complete and (
                len(produced_artifacts) == len(subtask.expected_artifacts)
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
        git_status_output = self._git_status(request.repo_path)
        git_status_clean = git_status_output.strip() == ""
        final_status = (
            "ACCEPT"
            if not failed_subtasks and ownership_clean and expected_artifacts_complete and git_status_clean
            else "REJECT"
        )
        skipped_subtasks.extend(
            record.subtask_id for record in records if record.status == "SKIPPED" and record.subtask_id not in skipped_subtasks
        )
        final_gate_payload = {
            "final_gate": {
                "status": final_status,
                "task_id": request.plan.task_id,
                "passed_subtasks": [item for item in passed_subtasks],
                "failed_subtasks": [item for item in failed_subtasks],
                "skipped_subtasks": [item for item in skipped_subtasks],
                "ownership_clean": ownership_clean,
                "expected_artifacts_complete": expected_artifacts_complete,
                "git_status_clean": git_status_clean,
            }
        }

        trace_path = supervisor_root / "subtask_execution_trace.yaml"
        results_path = supervisor_root / "subtask_results.yaml"
        final_gate_path = supervisor_root / "final_gate.yaml"
        trace_path.write_text(dump_yaml(trace_payload), encoding="utf-8")
        results_path.write_text(dump_yaml(results_payload), encoding="utf-8")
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
            final_gate_path=final_gate_path,
            records=tuple(records),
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
    ) -> tuple[str, ...]:
        produced: list[str] = []
        for artifact in subtask.expected_artifacts:
            source = worktree_path / artifact.normalized
            if not source.exists():
                continue
            destination = self._stored_artifact_path(request.artifact_root, subtask.subtask_id, artifact)
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, destination)
            produced.append(artifact.render())
        return tuple(produced)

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


def load_task_split_plan(path: Path) -> TaskSplitPlan:
    return TaskSplitPlan.from_mapping(parse_yaml_mapping(path.read_text(encoding="utf-8")))
