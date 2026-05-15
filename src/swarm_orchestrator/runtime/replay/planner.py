from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from ...contracts import SupervisorWorkerSpec
from ..dependency_dag import ValidatedDependencyDag
from ..state import ArtifactTrustState, WorkerTrustState, load_recovery_state


@dataclass(frozen=True, slots=True)
class WorkerReplayDecision:
    worker_id: str
    source_state: str
    effective_state: str
    can_reuse_artifact: bool
    must_rerun_worker: bool
    must_block_downstream: bool
    reason: str
    artifact_ids: tuple[str, ...]
    producer_commit: str | None
    validation_report_path: str | None


@dataclass(frozen=True, slots=True)
class ReplayPlan:
    run_id: str
    source_run_id: str
    source_artifact_root: Path
    payload: dict[str, Any]
    decisions: dict[str, WorkerReplayDecision]

    @property
    def reusable_workers(self) -> tuple[str, ...]:
        return tuple(worker_id for worker_id, decision in self.decisions.items() if decision.can_reuse_artifact)

    @property
    def rerun_workers(self) -> tuple[str, ...]:
        return tuple(worker_id for worker_id, decision in self.decisions.items() if decision.must_rerun_worker)

    @property
    def blocked_workers(self) -> tuple[str, ...]:
        return tuple(
            worker_id
            for worker_id, decision in self.decisions.items()
            if decision.effective_state in {WorkerTrustState.BLOCKED_UPSTREAM.value, WorkerTrustState.INVALIDATED.value}
        )

    def can_reuse(self, worker_id: str) -> bool:
        decision = self.decisions.get(worker_id)
        return bool(decision is not None and decision.can_reuse_artifact)

    def decision_for(self, worker_id: str) -> WorkerReplayDecision:
        return self.decisions[worker_id]


class RecoveryPlanner:
    def plan_from_artifact_root(
        self,
        *,
        run_id: str,
        source_run_id: str,
        source_artifact_root: Path,
        dag: ValidatedDependencyDag,
        workers_by_id: dict[str, SupervisorWorkerSpec],
        current_frozen_base_ref: str | None = None,
    ) -> ReplayPlan:
        run_state, worker_state, artifact_lineage = load_recovery_state(artifact_root=source_artifact_root)
        workers_payload = worker_state.get("workers")
        if not isinstance(workers_payload, dict):
            workers_payload = {}
        artifacts_payload = artifact_lineage.get("artifacts")
        if not isinstance(artifacts_payload, list):
            artifacts_payload = []
        source_frozen_base_ref = _maybe_string(run_state.get("frozen_base_ref"))

        artifacts_by_worker: dict[str, list[dict[str, Any]]] = {}
        for record in artifacts_payload:
            if not isinstance(record, dict):
                continue
            worker_id = record.get("producer_worker")
            if not isinstance(worker_id, str) or worker_id == "":
                continue
            artifacts_by_worker.setdefault(worker_id, []).append(record)

        reusable_by_worker: dict[str, bool] = {}
        decisions: dict[str, WorkerReplayDecision] = {}
        worker_payload: dict[str, Any] = {}

        for worker_id in dag.topological_order:
            spec = workers_by_id[worker_id]
            state_payload = workers_payload.get(worker_id)
            if not isinstance(state_payload, dict):
                state_payload = {}
            source_state = _state_name(state_payload.get("state"))
            upstream_reusable = all(reusable_by_worker.get(dependency_id, False) for dependency_id in spec.depends_on)
            worker_artifacts = artifacts_by_worker.get(worker_id, [])
            artifacts_trusted = _artifacts_reusable(
                worker_artifacts=worker_artifacts,
                worker_id=worker_id,
                spec=spec,
                source_artifact_root=source_artifact_root,
                source_run_id=source_run_id,
            )
            validation_report_trusted = _validation_report_reusable(
                state_payload=state_payload,
                run_state=run_state,
            )
            base_ref_matches = current_frozen_base_ref in {None, source_frozen_base_ref}

            effective_state = source_state
            can_reuse_artifact = (
                source_state == WorkerTrustState.SUCCESS_TRUSTED.value
                and upstream_reusable
                and artifacts_trusted
                and validation_report_trusted
                and base_ref_matches
            )
            must_rerun_worker = not can_reuse_artifact
            must_block_downstream = not can_reuse_artifact

            if can_reuse_artifact:
                reason = "worker state and artifact lineage are trusted for replay"
            elif source_state == WorkerTrustState.SUCCESS_TRUSTED.value and not base_ref_matches:
                effective_state = WorkerTrustState.INVALIDATED.value
                reason = "trusted source worker invalidated because the frozen base ref changed"
            elif source_state == WorkerTrustState.SUCCESS_TRUSTED.value and not upstream_reusable:
                effective_state = WorkerTrustState.INVALIDATED.value
                reason = "trusted source worker invalidated because an upstream dependency must rerun"
            elif source_state == WorkerTrustState.SUCCESS_TRUSTED.value and not artifacts_trusted:
                effective_state = WorkerTrustState.INVALIDATED.value
                reason = "trusted source worker invalidated because artifact lineage is incomplete or untrusted"
            elif source_state == WorkerTrustState.SUCCESS_TRUSTED.value and not validation_report_trusted:
                effective_state = WorkerTrustState.INVALIDATED.value
                reason = "trusted source worker invalidated because its validation report is missing"
            elif source_state == WorkerTrustState.BLOCKED_UPSTREAM.value:
                reason = "worker was blocked by an upstream failure in the source run"
            elif source_state == WorkerTrustState.FAILED_UNTRUSTED.value:
                reason = "worker failed in the source run"
            elif source_state == WorkerTrustState.RUNNING.value:
                reason = "source run was interrupted while the worker was still running"
            else:
                reason = "worker has no reusable trusted output in the source run"

            producer_commit = _producer_commit(worker_artifacts)
            artifact_ids = tuple(sorted(record["artifact_id"] for record in worker_artifacts if "artifact_id" in record))
            decision = WorkerReplayDecision(
                worker_id=worker_id,
                source_state=source_state,
                effective_state=effective_state,
                can_reuse_artifact=can_reuse_artifact,
                must_rerun_worker=must_rerun_worker,
                must_block_downstream=must_block_downstream,
                reason=reason,
                artifact_ids=artifact_ids,
                producer_commit=producer_commit,
                validation_report_path=_maybe_string(state_payload.get("validation_report_path")),
            )
            decisions[worker_id] = decision
            reusable_by_worker[worker_id] = can_reuse_artifact
            worker_payload[worker_id] = {
                "worker_id": worker_id,
                "source_state": source_state,
                "effective_state": effective_state,
                "can_reuse_artifact": can_reuse_artifact,
                "must_rerun_worker": must_rerun_worker,
                "must_block_downstream": must_block_downstream,
                "reason": reason,
                "artifact_ids": list(artifact_ids),
                "producer_commit": producer_commit,
                "validation_report_path": decision.validation_report_path,
            }

        payload = {
            "schema_version": "v1",
            "run_id": run_id,
            "source_run_id": source_run_id,
            "generated_at": _timestamp(),
            "source_frozen_base_ref": source_frozen_base_ref,
            "current_frozen_base_ref": current_frozen_base_ref,
            "workers": worker_payload,
            "summary": {
                "reusable_workers": [worker_id for worker_id, decision in decisions.items() if decision.can_reuse_artifact],
                "rerun_workers": [worker_id for worker_id, decision in decisions.items() if decision.must_rerun_worker],
                "blocked_workers": [
                    worker_id
                    for worker_id, decision in decisions.items()
                    if decision.effective_state
                    in {WorkerTrustState.BLOCKED_UPSTREAM.value, WorkerTrustState.INVALIDATED.value}
                ],
            },
        }
        return ReplayPlan(
            run_id=run_id,
            source_run_id=source_run_id,
            source_artifact_root=source_artifact_root,
            payload=payload,
            decisions=decisions,
        )


def _state_name(value: Any) -> str:
    if isinstance(value, str) and value:
        return value
    return WorkerTrustState.NOT_STARTED.value


def _artifacts_reusable(
    *,
    worker_artifacts: list[dict[str, Any]],
    worker_id: str,
    spec: SupervisorWorkerSpec,
    source_artifact_root: Path,
    source_run_id: str,
) -> bool:
    if not worker_artifacts:
        return False
    expected_artifacts = {
        f"{worker_id}:{spec.expected_artifact}",
        f"{worker_id}:verification.yaml",
        f"{worker_id}:metrics.yaml",
        *(f"{worker_id}:{artifact_name}" for artifact_name in spec.produces),
    }
    seen_artifacts: set[str] = set()
    expected_dir = (source_artifact_root / "workers" / worker_id).resolve()
    for artifact in worker_artifacts:
        artifact_id = artifact.get("artifact_id")
        if not isinstance(artifact_id, str) or artifact_id == "":
            return False
        seen_artifacts.add(artifact_id)
        if artifact.get("trust_state") != ArtifactTrustState.TRUSTED.value:
            return False
        if artifact.get("replay_compatible") is not True:
            return False
        if artifact.get("source_run_id") != source_run_id:
            return False
        path_value = artifact.get("path")
        if not isinstance(path_value, str) or path_value == "":
            return False
        artifact_path = Path(path_value)
        try:
            resolved = artifact_path.resolve(strict=True)
        except FileNotFoundError:
            return False
        if not resolved.is_file():
            return False
        if expected_dir not in {resolved.parent, *resolved.parents}:
            return False
    return expected_artifacts.issubset(seen_artifacts)


def _producer_commit(worker_artifacts: list[dict[str, Any]]) -> str | None:
    commits = {
        str(record["producer_commit"])
        for record in worker_artifacts
        if isinstance(record.get("producer_commit"), str) and record["producer_commit"] != ""
    }
    if len(commits) == 1:
        return next(iter(commits))
    return None


def _maybe_string(value: Any) -> str | None:
    if isinstance(value, str) and value:
        return value
    return None


def _validation_report_reusable(
    *,
    state_payload: dict[str, Any],
    run_state: dict[str, Any],
) -> bool:
    path_value = _maybe_string(state_payload.get("validation_report_path"))
    if path_value is None:
        return False
    path = Path(path_value)
    try:
        resolved = path.resolve(strict=True)
    except FileNotFoundError:
        return False
    allowed_roots: list[Path] = []
    output_root = _maybe_string(run_state.get("output_root"))
    artifact_root = _maybe_string(run_state.get("artifact_root"))
    for root_value in (output_root, artifact_root):
        if root_value is None:
            continue
        allowed_roots.append(Path(root_value).resolve())
    return resolved.is_file() and any(root == resolved.parent or root in resolved.parents for root in allowed_roots)


def _timestamp() -> str:
    return datetime.now(UTC).replace(microsecond=0).isoformat().replace("+00:00", "Z")
