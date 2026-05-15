from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from enum import StrEnum
from pathlib import Path
from typing import Any

from ...contracts import ArtifactDependency, SupervisorWorkerSpec
from ..dependency_dag import ValidatedDependencyDag
from ..yamlish import dump_yaml, parse_yaml_mapping


class WorkerTrustState(StrEnum):
    NOT_STARTED = "NOT_STARTED"
    RUNNING = "RUNNING"
    SUCCESS_TRUSTED = "SUCCESS_TRUSTED"
    FAILED_UNTRUSTED = "FAILED_UNTRUSTED"
    BLOCKED_UPSTREAM = "BLOCKED_UPSTREAM"
    INVALIDATED = "INVALIDATED"


class ArtifactTrustState(StrEnum):
    TRUSTED = "TRUSTED"
    UNTRUSTED = "UNTRUSTED"
    INVALIDATED = "INVALIDATED"


@dataclass(frozen=True, slots=True)
class RecoveryPaths:
    run_state_path: Path
    worker_state_path: Path
    artifact_lineage_path: Path
    recovery_decision_path: Path
    replay_execution_trace_path: Path


class RecoveryStateStore:
    def __init__(
        self,
        *,
        run_id: str,
        base_branch: str,
        frozen_base_ref: str | None,
        artifact_root: Path,
        output_root: Path,
        dag: ValidatedDependencyDag,
        workers: list[SupervisorWorkerSpec],
        replay_source_run_id: str | None = None,
    ) -> None:
        supervisor_root = artifact_root / "supervisor"
        self.paths = RecoveryPaths(
            run_state_path=supervisor_root / "run_state.yaml",
            worker_state_path=supervisor_root / "worker_state.yaml",
            artifact_lineage_path=supervisor_root / "artifact_lineage.yaml",
            recovery_decision_path=supervisor_root / "recovery_decision.yaml",
            replay_execution_trace_path=supervisor_root / "replay_execution_trace.yaml",
        )
        self._artifact_root = artifact_root
        self._run_state: dict[str, Any] = {
            "schema_version": "v1",
            "run_id": run_id,
            "status": "RUNNING",
            "base_branch": base_branch,
            "frozen_base_ref": frozen_base_ref,
            "artifact_root": str(artifact_root),
            "output_root": str(output_root),
            "started_at": _timestamp(),
            "updated_at": _timestamp(),
            "completed_at": None,
            "worker_count": len(workers),
            "replay_source_run_id": replay_source_run_id,
            "execution_layers": [list(layer) for layer in dag.execution_layers],
            "cleanup": {},
            "final_gate_path": None,
            "recovery_decision_path": str(self.paths.recovery_decision_path),
            "replay_execution_trace_path": str(self.paths.replay_execution_trace_path),
            "counts": self._empty_counts(),
        }
        layer_by_worker = {
            worker_id: layer_index
            for layer_index, layer in enumerate(dag.execution_layers)
            for worker_id in layer
        }
        self._worker_state: dict[str, Any] = {
            "schema_version": "v1",
            "run_id": run_id,
            "workers": {
                worker.worker_id: {
                    "worker_id": worker.worker_id,
                    "task_id": worker.task_id,
                    "worker_branch": worker.branch,
                    "state": WorkerTrustState.NOT_STARTED.value,
                    "depends_on": list(worker.depends_on),
                    "consumes": [dependency.as_mapping() for dependency in worker.consumes],
                    "produces": list(worker.produces),
                    "layer": layer_by_worker[worker.worker_id],
                    "artifact_ids": [],
                    "artifact_trust_states": [],
                    "artifact_path": None,
                    "validation_report_path": None,
                    "worker_head_sha": None,
                    "worker_commit_count": None,
                    "failure_code": None,
                    "failure_reason": None,
                    "dependency_input_dir": None,
                    "reused_from_run_id": None,
                    "updated_at": _timestamp(),
                }
                for worker in workers
            },
        }
        self._artifact_lineage: dict[str, Any] = {
            "schema_version": "v1",
            "run_id": run_id,
            "artifacts": [],
        }

    def initialize(self) -> RecoveryPaths:
        self.paths.run_state_path.parent.mkdir(parents=True, exist_ok=True)
        self._persist_all()
        return self.paths

    def mark_worker_running(self, *, worker_id: str, dependency_input_dir: Path | None) -> None:
        worker = self._worker(worker_id)
        worker["state"] = WorkerTrustState.RUNNING.value
        worker["dependency_input_dir"] = str(dependency_input_dir) if dependency_input_dir is not None else None
        worker["updated_at"] = _timestamp()
        self._touch_run_state()
        self._persist_worker_state()
        self._persist_run_state()

    def record_worker_result(
        self,
        *,
        worker_id: str,
        state: WorkerTrustState,
        artifact_path: Path,
        validation_report_path: Path,
        worker_head_sha: str | None,
        worker_commit_count: int | None,
        failure_code: str | None,
        failure_reason: str | None,
        dependency_input_dir: Path | None,
        collected_artifacts: dict[str, Path],
        consumes: tuple[ArtifactDependency, ...],
        artifact_trust_state: ArtifactTrustState,
        replay_compatible: bool,
        source_run_id: str | None = None,
        reused_from_run_id: str | None = None,
    ) -> None:
        artifact_ids = self._record_artifacts(
            worker_id=worker_id,
            collected_artifacts=collected_artifacts,
            producer_commit=worker_head_sha,
            consumes=consumes,
            trust_state=artifact_trust_state,
            replay_compatible=replay_compatible,
            source_run_id=source_run_id,
        )
        worker = self._worker(worker_id)
        worker["state"] = state.value
        worker["artifact_ids"] = artifact_ids
        worker["artifact_trust_states"] = [artifact_trust_state.value for _artifact_id in artifact_ids]
        worker["artifact_path"] = str(artifact_path)
        worker["validation_report_path"] = str(validation_report_path)
        worker["worker_head_sha"] = worker_head_sha
        worker["worker_commit_count"] = worker_commit_count
        worker["failure_code"] = failure_code
        worker["failure_reason"] = failure_reason
        worker["dependency_input_dir"] = str(dependency_input_dir) if dependency_input_dir is not None else None
        worker["reused_from_run_id"] = reused_from_run_id
        worker["updated_at"] = _timestamp()
        self._touch_run_state()
        self._persist_worker_state()
        self._persist_artifact_lineage()
        self._persist_run_state()

    def record_blocked_worker(
        self,
        *,
        worker_id: str,
        failure_code: str,
        failure_reason: str,
    ) -> None:
        worker = self._worker(worker_id)
        worker["state"] = WorkerTrustState.BLOCKED_UPSTREAM.value
        worker["failure_code"] = failure_code
        worker["failure_reason"] = failure_reason
        worker["updated_at"] = _timestamp()
        self._touch_run_state()
        self._persist_worker_state()
        self._persist_run_state()

    def write_recovery_decision(self, payload: dict[str, Any]) -> None:
        self.paths.recovery_decision_path.write_text(dump_yaml(payload), encoding="utf-8")
        self._run_state["recovery_decision_path"] = str(self.paths.recovery_decision_path)
        self._touch_run_state()
        self._persist_run_state()

    def write_replay_execution_trace(self, payload: dict[str, Any]) -> None:
        self.paths.replay_execution_trace_path.write_text(dump_yaml(payload), encoding="utf-8")
        self._run_state["replay_execution_trace_path"] = str(self.paths.replay_execution_trace_path)
        self._touch_run_state()
        self._persist_run_state()

    def finalize_run(
        self,
        *,
        status: str,
        cleanup: dict[str, Any],
        final_gate_path: Path,
    ) -> None:
        self._run_state["status"] = status
        self._run_state["cleanup"] = cleanup
        self._run_state["final_gate_path"] = str(final_gate_path)
        self._run_state["completed_at"] = _timestamp()
        self._touch_run_state()
        self._persist_run_state()

    def _record_artifacts(
        self,
        *,
        worker_id: str,
        collected_artifacts: dict[str, Path],
        producer_commit: str | None,
        consumes: tuple[ArtifactDependency, ...],
        trust_state: ArtifactTrustState,
        replay_compatible: bool,
        source_run_id: str | None,
    ) -> list[str]:
        artifact_ids: list[str] = []
        for artifact_name, artifact_path in sorted(collected_artifacts.items()):
            artifact_id = f"{worker_id}:{artifact_name}"
            artifact_ids.append(artifact_id)
            self._artifact_lineage["artifacts"].append(
                {
                "artifact_id": artifact_id,
                "producer_worker": worker_id,
                "producer_commit": producer_commit,
                "upstream_dependencies": [dependency.as_mapping() for dependency in consumes],
                "trust_state": trust_state.value,
                "creation_timestamp": _timestamp(),
                "replay_compatible": replay_compatible,
                "path": str(artifact_path),
                "source_run_id": source_run_id or self._artifact_lineage["run_id"],
                }
            )
        return artifact_ids

    def _worker(self, worker_id: str) -> dict[str, Any]:
        workers = self._worker_state["workers"]
        if worker_id not in workers:
            raise KeyError(f"Unknown worker_id: {worker_id}")
        return workers[worker_id]

    def _touch_run_state(self) -> None:
        self._run_state["updated_at"] = _timestamp()
        self._run_state["counts"] = self._counts()

    def _counts(self) -> dict[str, int]:
        counts = self._empty_counts()
        for worker in self._worker_state["workers"].values():
            state = worker["state"]
            if state == WorkerTrustState.SUCCESS_TRUSTED.value:
                counts["success_trusted"] += 1
            elif state == WorkerTrustState.FAILED_UNTRUSTED.value:
                counts["failed_untrusted"] += 1
            elif state == WorkerTrustState.BLOCKED_UPSTREAM.value:
                counts["blocked_upstream"] += 1
            elif state == WorkerTrustState.INVALIDATED.value:
                counts["invalidated"] += 1
            elif state == WorkerTrustState.RUNNING.value:
                counts["running"] += 1
            elif state == WorkerTrustState.NOT_STARTED.value:
                counts["not_started"] += 1
        return counts

    def _empty_counts(self) -> dict[str, int]:
        return {
            "not_started": 0,
            "running": 0,
            "success_trusted": 0,
            "failed_untrusted": 0,
            "blocked_upstream": 0,
            "invalidated": 0,
        }

    def _persist_all(self) -> None:
        self._persist_run_state()
        self._persist_worker_state()
        self._persist_artifact_lineage()

    def _persist_run_state(self) -> None:
        self.paths.run_state_path.write_text(dump_yaml(self._run_state), encoding="utf-8")

    def _persist_worker_state(self) -> None:
        self.paths.worker_state_path.write_text(dump_yaml(self._worker_state), encoding="utf-8")

    def _persist_artifact_lineage(self) -> None:
        self.paths.artifact_lineage_path.write_text(dump_yaml(self._artifact_lineage), encoding="utf-8")


def load_recovery_state(*, artifact_root: Path) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any]]:
    supervisor_root = artifact_root / "supervisor"
    return (
        _load_yaml_mapping(supervisor_root / "run_state.yaml"),
        _load_yaml_mapping(supervisor_root / "worker_state.yaml"),
        _load_yaml_mapping(supervisor_root / "artifact_lineage.yaml"),
    )


def _load_yaml_mapping(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {}
    try:
        return parse_yaml_mapping(path.read_text(encoding="utf-8"))
    except ValueError:
        return {}


def _timestamp() -> str:
    return datetime.now(UTC).replace(microsecond=0).isoformat().replace("+00:00", "Z")
