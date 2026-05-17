from __future__ import annotations

from concurrent.futures import Future, ThreadPoolExecutor
from copy import deepcopy
from dataclasses import asdict, dataclass
import json
from pathlib import Path
from typing import Any, Callable

from ..commands import run_command
from ..contracts import SupervisorWorkerSpec
from .artifact_bus import ArtifactBus, ArtifactBusError
from .dependency_dag import DependencyDagValidator, ValidatedDependencyDag
from .merge_gate import MergeAutomationController
from .replay import RecoveryPlanner, ReplayPlan
from .real_worker import RealCodexWorkerRequest
from .result_validation import RealCodexWorkerValidationRunner, RuntimeFailureCode
from .state import ArtifactTrustState, RecoveryStateStore, WorkerTrustState
from .supervisor_digest_gate import SupervisorDigestGateGenerator
from .yamlish import dump_yaml


DEFAULT_SYSTEM_PARALLEL_WORKER_LIMIT = 4


@dataclass(slots=True)
class MultiWorkerSupervisorRequest:
    repo_path: Path
    base_branch: str
    docker_image: str
    output_root: Path
    final_gate_path: Path
    run_id: str
    workers: list[SupervisorWorkerSpec]
    artifact_root: Path | None = None
    replay_from_run_id: str | None = None
    replay_artifact_root: Path | None = None
    required_worker_artifacts: tuple[str, ...] = ("agent_result.yaml", "verification.yaml", "metrics.yaml")
    timeout_seconds: int = 300
    auto_merge_enabled: bool = False
    parallel_execution: bool = True
    system_parallel_worker_limit: int | None = None

    def __post_init__(self) -> None:
        if self.system_parallel_worker_limit is not None and self.system_parallel_worker_limit < 1:
            raise ValueError("system_parallel_worker_limit must be at least 1 when provided.")


@dataclass(slots=True)
class WorkerSummary:
    passed: bool
    status: str
    artifact: str
    artifact_path: Path
    codex_exit_code: int | None
    container_exit_code: int | None
    worker_branch: str
    failure_code: str | None
    failure_reason: str | None
    validation_report_path: Path
    worker_commit_count: int | None
    collected_artifacts: dict[str, Path]
    artifact_bus_dir: Path | None
    worker_head_sha: str | None = None
    dependency_input_dir: Path | None = None
    depends_on: tuple[str, ...] = ()
    worker_state: str | None = None
    artifact_trust_state: str | None = None
    reused_from_run_id: str | None = None


@dataclass(slots=True)
class SupervisorCleanupSummary:
    git_status_clean: bool
    orphan_worktrees: bool
    temp_prompt_files: bool
    git_status_output: str
    orphan_worktree_output: str
    temp_prompt_files_output: str


@dataclass(slots=True)
class MultiWorkerSupervisorResult:
    run_id: str
    status: str
    passed: bool
    frozen_base_ref: str | None
    worker_count: int
    success_count: int
    failure_count: int
    blocked_count: int
    workers: dict[str, WorkerSummary]
    cleanup: SupervisorCleanupSummary
    artifact_root: Path
    reactor_digest_path: Path
    dag_execution_trace_path: Path
    execution_layers: tuple[tuple[str, ...], ...]
    blocking_failures: list[dict[str, str]]
    final_gate_path: Path
    supervisor_result_path: Path
    run_state_path: Path
    worker_state_path: Path
    artifact_lineage_path: Path
    recovery_decision_path: Path
    replay_execution_trace_path: Path
    merge_gate_path: Path
    merge_result_path: Path


WorkerRunnerFactory = Callable[[SupervisorWorkerSpec], RealCodexWorkerValidationRunner]


class MultiWorkerSupervisorRunner:
    def __init__(
        self,
        *,
        worker_runner_factory: WorkerRunnerFactory | None = None,
        reactor_digest_generator: Any | None = None,
        final_gate_generator: SupervisorDigestGateGenerator | None = None,
        recovery_planner: RecoveryPlanner | None = None,
    ) -> None:
        self._worker_runner_factory = worker_runner_factory or (lambda _spec: RealCodexWorkerValidationRunner())
        self._dag_validator = DependencyDagValidator()
        if reactor_digest_generator is None:
            from ..reactor import ReactorDigestGenerator

            self._reactor_digest_generator = ReactorDigestGenerator()
        else:
            self._reactor_digest_generator = reactor_digest_generator
        self._final_gate_generator = final_gate_generator or SupervisorDigestGateGenerator()
        self._recovery_planner = recovery_planner or RecoveryPlanner()
        self._merge_automation = MergeAutomationController()
        self._frozen_base_ref: str | None = None

    def _effective_system_parallel_worker_limit(self, request: MultiWorkerSupervisorRequest) -> int:
        if not request.parallel_execution:
            return 1
        return request.system_parallel_worker_limit or DEFAULT_SYSTEM_PARALLEL_WORKER_LIMIT

    def _layer_parallelism(self, *, request: MultiWorkerSupervisorRequest, runnable_worker_count: int) -> int:
        if runnable_worker_count <= 0:
            return 0
        return min(runnable_worker_count, self._effective_system_parallel_worker_limit(request))

    def _block_downstream_layers(
        self,
        *,
        request: MultiWorkerSupervisorRequest,
        dag: ValidatedDependencyDag,
        workers_by_id: dict[str, SupervisorWorkerSpec],
        worker_summaries: dict[str, WorkerSummary],
        trace_states: dict[str, dict[str, Any]],
        recovery_state: RecoveryStateStore,
        start_layer_index: int,
        blocked_by: list[str],
    ) -> None:
        for layer_index in range(start_layer_index, len(dag.execution_layers)):
            for worker_id in dag.execution_layers[layer_index]:
                if worker_id in worker_summaries:
                    continue
                spec = workers_by_id[worker_id]
                failure_reason = "Earlier execution layer failed: " + ", ".join(blocked_by)
                worker_summaries[worker_id] = self._blocked_worker_summary(
                    request=request,
                    spec=spec,
                    failure_reason=failure_reason,
                )
                trace_states[worker_id] = {
                    "state": "blocked",
                    "layer": layer_index,
                    "reason": RuntimeFailureCode.UPSTREAM_WORKER_FAILED.value,
                    "blocked_by": blocked_by,
                }
                self._record_blocked_worker_commit(
                    recovery_state=recovery_state,
                    worker_id=worker_id,
                    failure_code=RuntimeFailureCode.UPSTREAM_WORKER_FAILED.value,
                    failure_reason=failure_reason,
                )

    def _completed_workers_snapshot(self, worker_summaries: dict[str, WorkerSummary]) -> frozenset[str]:
        return frozenset(
            worker_id
            for worker_id, summary in worker_summaries.items()
            if summary.status == "success"
        )

    def _record_blocked_worker_commit(
        self,
        *,
        recovery_state: RecoveryStateStore,
        worker_id: str,
        failure_code: str,
        failure_reason: str,
    ) -> None:
        recovery_state.record_blocked_worker(
            worker_id=worker_id,
            failure_code=failure_code,
            failure_reason=failure_reason,
        )

    def _record_worker_result_commit(
        self,
        *,
        recovery_state: RecoveryStateStore,
        request: MultiWorkerSupervisorRequest,
        spec: SupervisorWorkerSpec,
        worker_summary: WorkerSummary,
    ) -> None:
        recovery_state.record_worker_result(
            worker_id=spec.worker_id,
            state=self._recovery_state_for_summary(worker_summary),
            artifact_path=worker_summary.artifact_path,
            validation_report_path=worker_summary.validation_report_path,
            worker_head_sha=worker_summary.worker_head_sha,
            worker_commit_count=worker_summary.worker_commit_count,
            failure_code=worker_summary.failure_code,
            failure_reason=worker_summary.failure_reason,
            dependency_input_dir=worker_summary.dependency_input_dir,
            collected_artifacts=worker_summary.collected_artifacts,
            consumes=spec.consumes,
            artifact_trust_state=self._artifact_trust_for_summary(worker_summary),
            replay_compatible=worker_summary.status == "success",
            source_run_id=request.replay_from_run_id if worker_summary.reused_from_run_id is not None else None,
            reused_from_run_id=worker_summary.reused_from_run_id,
        )

    def run(self, request: MultiWorkerSupervisorRequest) -> MultiWorkerSupervisorResult:
        request.output_root.mkdir(parents=True, exist_ok=True)
        request.final_gate_path.parent.mkdir(parents=True, exist_ok=True)
        artifact_root = request.artifact_root or (request.repo_path / ".artifacts" / request.run_id)
        dag = self._dag_validator.validate(request.workers)
        workers_by_id = {worker.worker_id: worker for worker in request.workers}
        frozen_base_ref = self._resolve_frozen_base_ref(repo_path=request.repo_path, base_branch=request.base_branch)
        self._frozen_base_ref = frozen_base_ref
        recovery_state = RecoveryStateStore(
            run_id=request.run_id,
            base_branch=request.base_branch,
            frozen_base_ref=frozen_base_ref,
            artifact_root=artifact_root,
            output_root=request.output_root,
            dag=dag,
            workers=request.workers,
            replay_source_run_id=request.replay_from_run_id,
        )
        recovery_paths = recovery_state.initialize()
        replay_plan = self._resolve_replay_plan(
            request=request,
            dag=dag,
            workers_by_id=workers_by_id,
            frozen_base_ref=frozen_base_ref,
        )
        if replay_plan is not None:
            recovery_state.write_recovery_decision(replay_plan.payload)

        workers_root = request.output_root / "workers"
        workers_root.mkdir(parents=True, exist_ok=True)
        artifact_bus = ArtifactBus(repo_path=request.repo_path, root=artifact_root)
        artifact_bus.prepare_layout()
        worker_summaries, dag_execution_trace_path, execution_order = self._run_dag(
            request=request,
            dag=dag,
            workers_by_id=workers_by_id,
            workers_root=workers_root,
            artifact_bus=artifact_bus,
            recovery_state=recovery_state,
            replay_plan=replay_plan,
        )

        cleanup = self._verify_cleanup(request.repo_path)
        reactor_digest_path = self._reactor_digest_generator.generate(run_id=request.run_id, artifact_root=artifact_root)
        if replay_plan is None:
            replay_plan = self._recovery_planner.plan_from_artifact_root(
                run_id=request.run_id,
                source_run_id=request.run_id,
                source_artifact_root=artifact_root,
                dag=dag,
                workers_by_id=workers_by_id,
                current_frozen_base_ref=frozen_base_ref,
            )
            recovery_state.write_recovery_decision(replay_plan.payload)
        replay_trace = self._replay_trace_payload(
            request=request,
            dag=dag,
            replay_plan=replay_plan,
            execution_order=execution_order,
        )
        recovery_state.write_replay_execution_trace(replay_trace)
        merge_gate = self._merge_automation.generate_merge_gate(
            run_id=request.run_id,
            repo_path=request.repo_path,
            artifact_root=artifact_root,
            base_branch=request.base_branch,
            frozen_base_ref=frozen_base_ref,
            worker_order=dag.topological_order,
            worker_summaries=worker_summaries,
            replay_source_run_id=request.replay_from_run_id,
            auto_merge_enabled=request.auto_merge_enabled,
        )
        merge_result = self._merge_automation.execute_auto_merge(
            repo_path=request.repo_path,
            base_branch=request.base_branch,
            evaluation=merge_gate,
            auto_merge_enabled=request.auto_merge_enabled,
        )
        final_gate = self._final_gate_generator.generate(
            run_id=request.run_id,
            repo_path=request.repo_path,
            artifact_root=artifact_root,
            final_gate_path=request.final_gate_path,
            cleanup=cleanup,
            recovery_decision_path=recovery_paths.recovery_decision_path,
            replay_execution_trace_path=recovery_paths.replay_execution_trace_path,
            merge_gate_path=merge_gate.gate_path,
            merge_result_path=merge_gate.result_path,
            auto_merge_enabled=request.auto_merge_enabled,
        )
        passed = bool(final_gate["passed"])
        success_count = sum(1 for summary in worker_summaries.values() if summary.status == "success")
        failure_count = sum(1 for summary in worker_summaries.values() if summary.status == "failure")
        blocked_count = sum(1 for summary in worker_summaries.values() if summary.status == "blocked")
        status = "success" if passed else "failure"
        recovery_state.finalize_run(
            status="SUCCESS" if passed else "FAILED",
            cleanup=asdict(cleanup),
            final_gate_path=request.final_gate_path,
        )

        supervisor_result_path = request.output_root / "supervisor-result.json"
        result = MultiWorkerSupervisorResult(
            run_id=request.run_id,
            status=status,
            passed=passed,
            frozen_base_ref=frozen_base_ref,
            worker_count=len(worker_summaries),
            success_count=success_count,
            failure_count=failure_count,
            blocked_count=blocked_count,
            workers=worker_summaries,
            cleanup=cleanup,
            artifact_root=artifact_root,
            reactor_digest_path=reactor_digest_path,
            dag_execution_trace_path=dag_execution_trace_path,
            execution_layers=dag.execution_layers,
            blocking_failures=list(final_gate["blocking_failures"]),
            final_gate_path=request.final_gate_path,
            supervisor_result_path=supervisor_result_path,
            run_state_path=recovery_paths.run_state_path,
            worker_state_path=recovery_paths.worker_state_path,
            artifact_lineage_path=recovery_paths.artifact_lineage_path,
            recovery_decision_path=recovery_paths.recovery_decision_path,
            replay_execution_trace_path=recovery_paths.replay_execution_trace_path,
            merge_gate_path=merge_gate.gate_path,
            merge_result_path=merge_result["result_path"],
        )
        supervisor_result_path.write_text(
            json.dumps(self._to_jsonable(result), indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )
        return result

    def _run_dag(
        self,
        *,
        request: MultiWorkerSupervisorRequest,
        dag: ValidatedDependencyDag,
        workers_by_id: dict[str, SupervisorWorkerSpec],
        workers_root: Path,
        artifact_bus: ArtifactBus,
        recovery_state: RecoveryStateStore,
        replay_plan: ReplayPlan | None,
    ) -> tuple[dict[str, WorkerSummary], Path, list[str]]:
        execution_order: list[str] = []
        trace_states: dict[str, dict[str, Any]] = {}
        worker_summaries: dict[str, WorkerSummary] = {}

        for layer_index, layer in enumerate(dag.execution_layers):
            completed_snapshot = deepcopy(worker_summaries)
            completed_workers_snapshot = self._completed_workers_snapshot(completed_snapshot)
            layer_summaries: dict[str, WorkerSummary] = {}
            layer_traces: dict[str, dict[str, Any]] = {}
            runnable_specs: list[SupervisorWorkerSpec] = []

            for worker_id in layer:
                spec = workers_by_id[worker_id]
                blocking_dependencies = [
                    dependency_id
                    for dependency_id in spec.depends_on
                    if completed_snapshot[dependency_id].status != "success"
                ]
                if blocking_dependencies:
                    failure_reason = "Upstream dependency failed: " + ", ".join(blocking_dependencies)
                    layer_summaries[worker_id] = self._blocked_worker_summary(
                        request=request,
                        spec=spec,
                        failure_reason=failure_reason,
                    )
                    layer_traces[worker_id] = {
                        "state": "blocked",
                        "layer": layer_index,
                        "reason": RuntimeFailureCode.UPSTREAM_WORKER_FAILED.value,
                        "blocked_by": blocking_dependencies,
                    }
                    continue

                if replay_plan is not None and replay_plan.can_reuse(worker_id):
                    try:
                        worker_summary = self._reused_worker_summary(
                            request=request,
                            spec=spec,
                            artifact_bus=artifact_bus,
                            replay_plan=replay_plan,
                        )
                    except ArtifactBusError as exc:
                        worker_summary = self._dependency_failure_summary(
                            request=request,
                            spec=spec,
                            failure_code=self._artifact_bus_error_code(exc),
                            failure_reason=exc.message,
                        )
                    layer_summaries[worker_id] = worker_summary
                    trace_state: dict[str, Any] = {
                        "state": worker_summary.status,
                        "layer": layer_index,
                        "reused": True,
                        "source_run_id": request.replay_from_run_id,
                    }
                    if worker_summary.failure_code is not None:
                        trace_state["reason"] = worker_summary.failure_code
                    layer_traces[worker_id] = trace_state
                    continue

                runnable_specs.append(spec)

            layer_parallelism = self._layer_parallelism(
                request=request,
                runnable_worker_count=len(runnable_specs),
            )
            layer_futures: dict[str, Future[WorkerSummary]] = {}

            if layer_parallelism == 1:
                for spec in runnable_specs:
                    execution_order.append(spec.worker_id)
                    recovery_state.mark_worker_running(
                        worker_id=spec.worker_id,
                        dependency_input_dir=None,
                    )
                    layer_summaries[spec.worker_id] = self._run_worker(
                        request=request,
                        spec=spec,
                        workers_root=workers_root,
                        artifact_bus=artifact_bus,
                        completed_workers_snapshot=completed_workers_snapshot,
                    )
            elif layer_parallelism > 1:
                for spec in runnable_specs:
                    execution_order.append(spec.worker_id)
                    recovery_state.mark_worker_running(
                        worker_id=spec.worker_id,
                        dependency_input_dir=None,
                    )
                with ThreadPoolExecutor(max_workers=layer_parallelism) as executor:
                    for spec in runnable_specs:
                        layer_futures[spec.worker_id] = executor.submit(
                            self._run_worker,
                            request=request,
                            spec=spec,
                            workers_root=workers_root,
                            artifact_bus=artifact_bus,
                            completed_workers_snapshot=completed_workers_snapshot,
                        )
                    for spec in runnable_specs:
                        layer_summaries[spec.worker_id] = layer_futures[spec.worker_id].result()

            for worker_id in layer:
                spec = workers_by_id[worker_id]
                worker_summary = layer_summaries[worker_id]
                worker_summaries[worker_id] = worker_summary

                if worker_id not in layer_traces:
                    trace_state = {
                        "state": worker_summary.status,
                        "layer": layer_index,
                    }
                    if worker_summary.failure_code is not None:
                        trace_state["reason"] = worker_summary.failure_code
                    trace_states[worker_id] = trace_state
                else:
                    trace_states[worker_id] = layer_traces[worker_id]

                if worker_summary.status == "blocked":
                    self._record_blocked_worker_commit(
                        recovery_state=recovery_state,
                        worker_id=worker_id,
                        failure_code=RuntimeFailureCode.UPSTREAM_WORKER_FAILED.value,
                        failure_reason=worker_summary.failure_reason or "Upstream dependency failed.",
                    )
                    continue

                self._record_worker_result_commit(
                    recovery_state=recovery_state,
                    request=request,
                    spec=spec,
                    worker_summary=worker_summary,
                )

            layer_failures = [
                worker_id
                for worker_id in layer
                if worker_summaries[worker_id].status != "success"
            ]
            if layer_failures:
                self._block_downstream_layers(
                    request=request,
                    dag=dag,
                    workers_by_id=workers_by_id,
                    worker_summaries=worker_summaries,
                    trace_states=trace_states,
                    recovery_state=recovery_state,
                    start_layer_index=layer_index + 1,
                    blocked_by=layer_failures,
                )
                break

        trace_payload = {
            "run_id": request.run_id,
            "execution_order": execution_order,
            "execution_layers": [list(layer) for layer in dag.execution_layers],
            "worker_states": trace_states,
        }
        trace_path = artifact_bus.root / "supervisor" / "dag_execution_trace.yaml"
        trace_path.write_text(dump_yaml(trace_payload), encoding="utf-8")
        return worker_summaries, trace_path, execution_order

    def _run_worker(
        self,
        *,
        request: MultiWorkerSupervisorRequest,
        spec: SupervisorWorkerSpec,
        workers_root: Path,
        artifact_bus: ArtifactBus,
        completed_workers_snapshot: frozenset[str],
    ) -> WorkerSummary:
        dependency_input_dir: Path | None = None
        try:
            dependency_snapshot = artifact_bus.stage_dependency_inputs(
                worker_id=spec.worker_id,
                consumes=spec.consumes,
                completed_workers=completed_workers_snapshot,
            )
            if dependency_snapshot is not None:
                dependency_input_dir = dependency_snapshot.input_dir
        except ArtifactBusError as exc:
            return self._dependency_failure_summary(
                request=request,
                spec=spec,
                failure_code=self._artifact_bus_error_code(exc),
                failure_reason=exc.message,
                dependency_input_dir=dependency_input_dir,
            )

        worker_request = RealCodexWorkerRequest(
            repo_path=request.repo_path,
            base_branch=self._frozen_base_ref or request.base_branch,
            docker_image=request.docker_image,
            output_root=workers_root,
            prompt=spec.prompt,
            worker_id=spec.worker_id,
            task_id=spec.task_id,
            worker_dirname=spec.resolved_worker_dirname(),
            worker_branch=spec.branch,
            dependency_input_host_path=dependency_input_dir,
            expected_artifact_name=spec.expected_artifact,
            timeout_seconds=request.timeout_seconds,
        )
        worker_result = self._worker_runner_factory(spec).run(worker_request)
        collected_artifacts: dict[str, Path] = {}
        artifact_bus_dir: Path | None = None
        passed = worker_result.ok
        failure_code = worker_result.failure_code.value if worker_result.failure_code is not None else None
        failure_reason = worker_result.failure_reason
        try:
            collected = artifact_bus.collect_worker_artifacts(
                worker_id=spec.worker_id,
                worker_root=worker_result.artifact_path.parent,
                required_files=self._required_collection_files(request=request, spec=spec),
            )
            collected_artifacts = collected.files
            artifact_bus_dir = collected.artifact_dir
        except ArtifactBusError as exc:
            passed = False
            if failure_code is None:
                failure_code = self._artifact_bus_error_code(exc)
                failure_reason = exc.message
        return WorkerSummary(
            passed=passed,
            status="success" if passed else "failure",
            artifact=spec.expected_artifact,
            artifact_path=worker_result.artifact_path,
            codex_exit_code=worker_result.codex_exit_code,
            container_exit_code=worker_result.container_exit_code,
            worker_branch=spec.branch,
            failure_code=failure_code,
            failure_reason=failure_reason,
            validation_report_path=worker_result.validation_report_path,
            worker_commit_count=worker_result.worker_commit_count,
            collected_artifacts=collected_artifacts,
            artifact_bus_dir=artifact_bus_dir,
            worker_head_sha=worker_result.worker_head_sha,
            dependency_input_dir=dependency_input_dir,
            depends_on=spec.depends_on,
            worker_state=(
                WorkerTrustState.SUCCESS_TRUSTED.value if passed else WorkerTrustState.FAILED_UNTRUSTED.value
            ),
            artifact_trust_state=ArtifactTrustState.TRUSTED.value if passed else ArtifactTrustState.UNTRUSTED.value,
            reused_from_run_id=None,
        )

    def _blocked_worker_summary(
        self,
        *,
        request: MultiWorkerSupervisorRequest,
        spec: SupervisorWorkerSpec,
        failure_reason: str,
    ) -> WorkerSummary:
        worker_root = request.output_root / "workers" / spec.task_id
        return WorkerSummary(
            passed=False,
            status="blocked",
            artifact=spec.expected_artifact,
            artifact_path=worker_root / spec.expected_artifact,
            codex_exit_code=None,
            container_exit_code=None,
            worker_branch=spec.branch,
            failure_code=RuntimeFailureCode.UPSTREAM_WORKER_FAILED.value,
            failure_reason=failure_reason,
            validation_report_path=worker_root / "worker-result.json",
            worker_commit_count=None,
            collected_artifacts={},
            artifact_bus_dir=None,
            worker_head_sha=None,
            dependency_input_dir=None,
            depends_on=spec.depends_on,
            worker_state=WorkerTrustState.BLOCKED_UPSTREAM.value,
            artifact_trust_state=None,
            reused_from_run_id=None,
        )

    def _dependency_failure_summary(
        self,
        *,
        request: MultiWorkerSupervisorRequest,
        spec: SupervisorWorkerSpec,
        failure_code: str,
        failure_reason: str,
        dependency_input_dir: Path | None = None,
    ) -> WorkerSummary:
        worker_root = request.output_root / "workers" / spec.task_id
        return WorkerSummary(
            passed=False,
            status="failure",
            artifact=spec.expected_artifact,
            artifact_path=worker_root / spec.expected_artifact,
            codex_exit_code=None,
            container_exit_code=None,
            worker_branch=spec.branch,
            failure_code=failure_code,
            failure_reason=failure_reason,
            validation_report_path=worker_root / "worker-result.json",
            worker_commit_count=None,
            collected_artifacts={},
            artifact_bus_dir=None,
            worker_head_sha=None,
            dependency_input_dir=dependency_input_dir,
            depends_on=spec.depends_on,
            worker_state=WorkerTrustState.FAILED_UNTRUSTED.value,
            artifact_trust_state=ArtifactTrustState.UNTRUSTED.value,
            reused_from_run_id=None,
        )

    def _reused_worker_summary(
        self,
        *,
        request: MultiWorkerSupervisorRequest,
        spec: SupervisorWorkerSpec,
        artifact_bus: ArtifactBus,
        replay_plan: ReplayPlan,
    ) -> WorkerSummary:
        decision = replay_plan.decision_for(spec.worker_id)
        source_dir = replay_plan.source_artifact_root / "workers" / spec.worker_id
        collected = artifact_bus.import_worker_artifacts(worker_id=spec.worker_id, source_dir=source_dir)
        artifact_path = collected.files.get(spec.expected_artifact, collected.artifact_dir / spec.expected_artifact)
        validation_report_path = Path(
            decision.validation_report_path
            or (replay_plan.source_artifact_root / "workers" / spec.worker_id / "worker-result.json")
        )
        return WorkerSummary(
            passed=True,
            status="success",
            artifact=spec.expected_artifact,
            artifact_path=artifact_path,
            codex_exit_code=None,
            container_exit_code=None,
            worker_branch=spec.branch,
            failure_code=None,
            failure_reason=None,
            validation_report_path=validation_report_path,
            worker_commit_count=self._load_worker_commit_count(validation_report_path),
            collected_artifacts=collected.files,
            artifact_bus_dir=collected.artifact_dir,
            worker_head_sha=decision.producer_commit,
            dependency_input_dir=None,
            depends_on=spec.depends_on,
            worker_state=WorkerTrustState.SUCCESS_TRUSTED.value,
            artifact_trust_state=ArtifactTrustState.TRUSTED.value,
            reused_from_run_id=replay_plan.source_run_id,
        )

    def _resolve_replay_plan(
        self,
        *,
        request: MultiWorkerSupervisorRequest,
        dag: ValidatedDependencyDag,
        workers_by_id: dict[str, SupervisorWorkerSpec],
        frozen_base_ref: str | None,
    ) -> ReplayPlan | None:
        if request.replay_from_run_id is None:
            return None
        source_artifact_root = request.replay_artifact_root or (request.repo_path / ".artifacts" / request.replay_from_run_id)
        return self._recovery_planner.plan_from_artifact_root(
            run_id=request.run_id,
            source_run_id=request.replay_from_run_id,
            source_artifact_root=source_artifact_root,
            dag=dag,
            workers_by_id=workers_by_id,
            current_frozen_base_ref=frozen_base_ref,
        )

    def _recovery_state_for_summary(self, summary: WorkerSummary) -> WorkerTrustState:
        if summary.worker_state is not None:
            return WorkerTrustState(summary.worker_state)
        if summary.status == "success":
            return WorkerTrustState.SUCCESS_TRUSTED
        if summary.status == "blocked":
            return WorkerTrustState.BLOCKED_UPSTREAM
        return WorkerTrustState.FAILED_UNTRUSTED

    def _artifact_trust_for_summary(self, summary: WorkerSummary) -> ArtifactTrustState:
        if summary.artifact_trust_state is not None:
            return ArtifactTrustState(summary.artifact_trust_state)
        if summary.status == "success":
            return ArtifactTrustState.TRUSTED
        return ArtifactTrustState.UNTRUSTED

    def _replay_trace_payload(
        self,
        *,
        request: MultiWorkerSupervisorRequest,
        dag: ValidatedDependencyDag,
        replay_plan: ReplayPlan,
        execution_order: list[str],
    ) -> dict[str, Any]:
        artifact_reuse: list[dict[str, Any]] = []
        for worker_id in replay_plan.reusable_workers:
            decision = replay_plan.decision_for(worker_id)
            artifact_reuse.append(
                {
                    "worker_id": worker_id,
                    "artifact_ids": list(decision.artifact_ids),
                    "source_run_id": replay_plan.source_run_id,
                }
            )
        return {
            "schema_version": "v1",
            "run_id": request.run_id,
            "source_run_id": replay_plan.source_run_id,
            "execution_layers": [list(layer) for layer in dag.execution_layers],
            "reused_workers": list(replay_plan.reusable_workers),
            "rerun_workers": execution_order,
            "blocked_workers": list(replay_plan.blocked_workers),
            "artifact_reuse": artifact_reuse,
        }

    def _verify_cleanup(self, repo_path: Path) -> SupervisorCleanupSummary:
        git_status = run_command(["git", "-C", repo_path, "status", "--short", "--untracked-files=all"])
        worktree_root = repo_path.parent / ".agent-worktrees"
        orphan_dirs = ""
        tmp_files = ""
        if worktree_root.exists():
            orphan_dirs = run_command(["find", worktree_root, "-mindepth", "1", "-maxdepth", "1"]).stdout
            tmp_files = run_command(["find", worktree_root, "-name", "prompt.txt", "-o", "-name", "*.tmp"]).stdout
        return SupervisorCleanupSummary(
            git_status_clean=git_status.stdout == "",
            orphan_worktrees=orphan_dirs.strip() != "",
            temp_prompt_files=tmp_files.strip() != "",
            git_status_output=git_status.stdout,
            orphan_worktree_output=orphan_dirs,
            temp_prompt_files_output=tmp_files,
        )

    def _artifact_bus_error_code(self, error: ArtifactBusError) -> str:
        if error.code == "DECLARED_ARTIFACT_MISSING":
            return RuntimeFailureCode.DECLARED_ARTIFACT_MISSING.value
        if error.code == "DEPENDENCY_NOT_READY":
            return RuntimeFailureCode.DEPENDENCY_NOT_READY.value
        if error.code == "ARTIFACT_MISSING":
            return RuntimeFailureCode.ARTIFACT_MISSING.value
        return RuntimeFailureCode.ARTIFACT_INVALID.value

    def _required_collection_files(
        self,
        *,
        request: MultiWorkerSupervisorRequest,
        spec: SupervisorWorkerSpec,
    ) -> tuple[str, ...]:
        files = list(request.required_worker_artifacts)
        if spec.expected_artifact not in files:
            files.insert(0, spec.expected_artifact)
        for artifact in spec.produces:
            if artifact not in files:
                files.append(artifact)
        return tuple(files)

    def _resolve_frozen_base_ref(self, *, repo_path: Path, base_branch: str) -> str | None:
        result = run_command(["git", "-C", repo_path, "rev-parse", base_branch])
        if result.return_code != 0:
            return None
        return result.stdout.strip() or None

    def _load_worker_commit_count(self, validation_report_path: Path) -> int | None:
        if not validation_report_path.exists():
            return None
        try:
            payload = json.loads(validation_report_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            return None
        value = payload.get("worker_commit_count")
        if isinstance(value, int):
            return value
        return None

    def _to_jsonable(self, result: MultiWorkerSupervisorResult) -> dict[str, Any]:
        return self._convert(asdict(result))

    def _convert(self, value: Any) -> Any:
        if isinstance(value, Path):
            return str(value)
        if isinstance(value, dict):
            return {key: self._convert(item) for key, item in value.items()}
        if isinstance(value, list):
            return [self._convert(item) for item in value]
        return value
