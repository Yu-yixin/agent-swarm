from __future__ import annotations

from concurrent.futures import FIRST_COMPLETED, Future, ThreadPoolExecutor, wait
import json
from pathlib import Path

from .adapters import AdapterRegistry, CodexWorkerAdapter
from .models import (
    OrchestrationResult,
    OrchestrationSpec,
    WorkerEvent,
    WorkerRecord,
    WorkerRuntimeContext,
    WorkerState,
    to_jsonable,
)
from .monitor import StatusMonitor
from .state_machine import transition
from .validation import ValidationFeedbackRouter, ValidationRunner
from .worktree import WorktreeManager


class OrchestrationError(RuntimeError):
    """Raised when orchestration setup or execution fails."""


class SwarmOrchestrator:
    def __init__(
        self,
        *,
        adapter_registry: AdapterRegistry | None = None,
        worktree_manager: WorktreeManager | None = None,
        validation_runner: ValidationRunner | None = None,
        validation_router: ValidationFeedbackRouter | None = None,
    ) -> None:
        self._adapter_registry = adapter_registry or AdapterRegistry([CodexWorkerAdapter()])
        self._worktree_manager = worktree_manager or WorktreeManager()
        self._validation_runner = validation_runner or ValidationRunner()
        self._validation_router = validation_router or ValidationFeedbackRouter()

    def run(self, spec: OrchestrationSpec) -> OrchestrationResult:
        if spec.run_root.exists() and any(spec.run_root.iterdir()):
            raise OrchestrationError(
                f"Run artifact directory already exists and is not empty: {spec.run_root}. "
                "Use a fresh run_id or remove the previous run artifacts first."
            )
        spec.run_root.mkdir(parents=True, exist_ok=True)
        manifest_path = spec.run_root / "manifest.json"
        event_log_path = spec.run_root / "events.jsonl"
        monitor = StatusMonitor(spec.run_id, event_log_path)
        worker_records = {worker.task_id: WorkerRecord(task=worker) for worker in spec.workers}

        self._validate_graph(spec)
        self._worktree_manager.ensure_repo_ready(spec)
        monitor.record(
            worker_id=None,
            state="run_ready",
            event="repo_ready",
            message="Repository checks passed.",
            data={"repo_path": spec.repo_path, "base_branch": spec.base_branch},
        )

        pending = {worker.task_id: worker for worker in spec.workers}
        running: dict[Future[WorkerRecord], str] = {}
        completed_successfully: set[str] = set()
        terminal: set[str] = set()

        with ThreadPoolExecutor(max_workers=spec.max_parallel_workers) as executor:
            while pending or running:
                cancelled_now = self._cancel_blocked_workers(
                    pending=pending,
                    records=worker_records,
                    terminal=terminal,
                    monitor=monitor,
                )
                terminal.update(cancelled_now)

                ready = [
                    worker
                    for worker in pending.values()
                    if set(worker.depends_on).issubset(completed_successfully)
                ]
                while ready and len(running) < spec.max_parallel_workers:
                    worker = ready.pop(0)
                    future = executor.submit(self._run_worker, spec, worker, worker_records[worker.task_id], monitor)
                    running[future] = worker.task_id
                    pending.pop(worker.task_id, None)

                if not running:
                    if pending:
                        unresolved = ", ".join(sorted(pending))
                        raise OrchestrationError(
                            f"No runnable workers remain. Check dependency failures for: {unresolved}"
                        )
                    break

                done, _ = wait(running.keys(), return_when=FIRST_COMPLETED)
                for future in done:
                    worker_id = running.pop(future)
                    record = future.result()
                    worker_records[worker_id] = record
                    terminal.add(worker_id)
                    if record.state == WorkerState.COMPLETED:
                        completed_successfully.add(worker_id)

        result = OrchestrationResult(
            spec=spec,
            workers=worker_records,
            event_log_path=event_log_path,
            manifest_path=manifest_path,
        )
        self._write_manifest(result, monitor)
        return result

    def _run_worker(
        self,
        spec: OrchestrationSpec,
        worker,
        record: WorkerRecord,
        monitor: StatusMonitor,
    ) -> WorkerRecord:
        context = WorkerRuntimeContext(
            run_root=spec.run_root,
            worker_root=spec.run_root / "workers" / worker.task_id,
            worktree_path=spec.run_root / "worktrees" / worker.task_id,
            dry_run=spec.dry_run,
        )

        try:
            self._advance(record, WorkerEvent.REPO_VALIDATED, monitor, "Worker repo checks acknowledged.")
            record.worktree_plan = self._worktree_manager.prepare_worktree(spec, worker)
            self._advance(
                record,
                WorkerEvent.PREPARE_WORKTREE,
                monitor,
                "Worker worktree prepared.",
                {"worktree_path": record.worktree_plan.worktree_path, "branch": record.worktree_plan.branch_name},
            )
            self._advance(record, WorkerEvent.QUEUE, monitor, "Worker queued for adapter launch.")

            adapter = self._adapter_registry.get(worker.adapter)
            record.launch_artifacts = adapter.prepare_launch(worker, context)
            self._advance(
                record,
                WorkerEvent.START,
                monitor,
                "Worker launch started.",
                {"command": list(record.launch_artifacts.command)},
            )
            record.launch_artifacts = adapter.launch(worker, context, record.launch_artifacts)
            if record.launch_artifacts.return_code not in (None, 0):
                raise OrchestrationError(
                    f"Worker '{worker.task_id}' launch failed with exit code "
                    f"{record.launch_artifacts.return_code}."
                )

            self._advance(
                record,
                WorkerEvent.REQUEST_VALIDATION,
                monitor,
                "Worker execution finished, validation requested.",
            )
            record.validation_result = self._validation_runner.run(worker, context)
            record.validation_feedback = self._validation_router.route(
                task=worker,
                context=context,
                validation_result=record.validation_result,
            )
            if record.validation_result.passed:
                self._advance(record, WorkerEvent.VALIDATION_PASSED, monitor, "Worker validation passed.")
            else:
                self._advance(
                    record,
                    WorkerEvent.VALIDATION_FAILED,
                    monitor,
                    record.validation_feedback.summary,
                )
            return record
        except Exception as exc:
            record.error = str(exc)
            if record.state not in {WorkerState.FAILED, WorkerState.CANCELLED}:
                record.state = transition(record.state, WorkerEvent.FAIL)
                monitor.record(
                    worker_id=worker.task_id,
                    state=record.state.value,
                    event=WorkerEvent.FAIL.value,
                    message=str(exc),
                )
            return record
        finally:
            if record.worktree_plan is not None:
                record.cleanup_performed = self._worktree_manager.cleanup_worktree(spec, record.worktree_plan)
                if record.cleanup_performed:
                    monitor.record(
                        worker_id=worker.task_id,
                        state=record.state.value,
                        event="cleanup",
                        message="Worker worktree cleaned up.",
                    )

    def _advance(
        self,
        record: WorkerRecord,
        event: WorkerEvent,
        monitor: StatusMonitor,
        message: str,
        data: dict[str, object] | None = None,
    ) -> None:
        record.state = transition(record.state, event)
        monitor.record(
            worker_id=record.task.task_id,
            state=record.state.value,
            event=event.value,
            message=message,
            data=data,
        )

    def _validate_graph(self, spec: OrchestrationSpec) -> None:
        workers = spec.worker_map()
        for worker in workers.values():
            for dependency in worker.depends_on:
                if dependency not in workers:
                    raise OrchestrationError(
                        f"Worker '{worker.task_id}' depends on unknown worker '{dependency}'."
                    )

        seen: set[str] = set()
        active: set[str] = set()

        def visit(worker_id: str) -> None:
            if worker_id in seen:
                return
            if worker_id in active:
                raise OrchestrationError(f"Dependency cycle detected at worker '{worker_id}'.")
            active.add(worker_id)
            for dependency in workers[worker_id].depends_on:
                visit(dependency)
            active.remove(worker_id)
            seen.add(worker_id)

        for worker_id in workers:
            visit(worker_id)

    def _cancel_blocked_workers(
        self,
        *,
        pending: dict[str, object],
        records: dict[str, WorkerRecord],
        terminal: set[str],
        monitor: StatusMonitor,
    ) -> set[str]:
        cancelled: set[str] = set()
        terminal_failures = {
            worker_id
            for worker_id in terminal
            if records[worker_id].state != WorkerState.COMPLETED
        }
        if not terminal_failures:
            return cancelled

        for worker_id, worker in list(pending.items()):
            if terminal_failures.intersection(worker.depends_on):
                record = records[worker_id]
                record.state = transition(record.state, WorkerEvent.CANCEL)
                record.error = (
                    "Cancelled because a dependency finished unsuccessfully: "
                    + ", ".join(sorted(terminal_failures.intersection(worker.depends_on)))
                )
                monitor.record(
                    worker_id=worker_id,
                    state=record.state.value,
                    event=WorkerEvent.CANCEL.value,
                    message=record.error,
                )
                pending.pop(worker_id, None)
                cancelled.add(worker_id)

        return cancelled

    def _write_manifest(self, result: OrchestrationResult, monitor: StatusMonitor) -> None:
        payload = {
            "run_id": result.spec.run_id,
            "repo_path": result.spec.repo_path,
            "base_branch": result.spec.base_branch,
            "dry_run": result.spec.dry_run,
            "max_parallel_workers": result.spec.max_parallel_workers,
            "succeeded": result.succeeded,
            "event_log_path": result.event_log_path,
            "workers": {
                worker_id: {
                    "state": record.state,
                    "error": record.error,
                    "cleanup_performed": record.cleanup_performed,
                    "worktree_plan": record.worktree_plan,
                    "launch_artifacts": record.launch_artifacts,
                    "validation_result": record.validation_result,
                    "validation_feedback": record.validation_feedback,
                }
                for worker_id, record in result.workers.items()
            },
            "status_snapshot": monitor.snapshot(),
        }
        result.manifest_path.write_text(
            json.dumps(to_jsonable(payload), indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )
