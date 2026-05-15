from __future__ import annotations

from dataclasses import dataclass

from ..contracts import ArtifactDependency, SupervisorWorkerSpec


@dataclass(slots=True)
class DependencyDagValidationError(ValueError):
    code: str
    message: str

    def __post_init__(self) -> None:
        ValueError.__init__(self, self.message)


@dataclass(frozen=True, slots=True)
class ValidatedDependencyDag:
    worker_ids: tuple[str, ...]
    topological_order: tuple[str, ...]
    execution_layers: tuple[tuple[str, ...], ...]


class DependencyDagValidator:
    def validate(self, workers: list[SupervisorWorkerSpec]) -> ValidatedDependencyDag:
        if not isinstance(workers, list) or not workers:
            raise DependencyDagValidationError(
                code="INVALID_DAG_SCHEMA",
                message="workers must be a non-empty list.",
            )

        workers_by_id: dict[str, SupervisorWorkerSpec] = {}
        declared_order: dict[str, int] = {}
        for index, worker in enumerate(workers):
            self._validate_worker_shape(worker)
            if worker.worker_id in workers_by_id:
                raise DependencyDagValidationError(
                    code="INVALID_DAG_SCHEMA",
                    message=f"Duplicate worker_id declared: {worker.worker_id}",
                )
            workers_by_id[worker.worker_id] = worker
            declared_order[worker.worker_id] = index

        dependency_map: dict[str, tuple[str, ...]] = {}
        for worker in workers:
            dependencies = tuple(worker.depends_on)
            for dependency_id in dependencies:
                if dependency_id not in workers_by_id:
                    raise DependencyDagValidationError(
                        code="INVALID_DAG_SCHEMA",
                        message=f"Worker {worker.worker_id} depends on unknown worker {dependency_id}.",
                    )
            dependency_map[worker.worker_id] = dependencies

        for worker in workers:
            dependency_set = set(dependency_map[worker.worker_id])
            for consume in worker.consumes:
                if consume.worker_id not in workers_by_id:
                    raise DependencyDagValidationError(
                        code="INVALID_DAG_SCHEMA",
                        message=(
                            f"Worker {worker.worker_id} consumes artifact from unknown worker "
                            f"{consume.worker_id}."
                        ),
                    )
                if consume.worker_id not in dependency_set:
                    raise DependencyDagValidationError(
                        code="INVALID_DAG_SCHEMA",
                        message=(
                            f"Worker {worker.worker_id} consumes {consume.artifact} from {consume.worker_id} "
                            "without declaring that dependency."
                        ),
                    )
                produced = set(workers_by_id[consume.worker_id].produces)
                if consume.artifact not in produced:
                    raise DependencyDagValidationError(
                        code="INVALID_DAG_SCHEMA",
                        message=(
                            f"Worker {worker.worker_id} consumes undeclared artifact {consume.artifact} "
                            f"from {consume.worker_id}."
                        ),
                    )

        remaining_dependencies = {worker_id: set(dependencies) for worker_id, dependencies in dependency_map.items()}
        remaining_workers = set(workers_by_id)
        topological_order: list[str] = []
        execution_layers: list[tuple[str, ...]] = []

        while remaining_workers:
            ready = sorted(
                (worker_id for worker_id in remaining_workers if not remaining_dependencies[worker_id]),
                key=lambda worker_id: declared_order[worker_id],
            )
            if not ready:
                cycle_members = sorted(remaining_workers, key=lambda worker_id: declared_order[worker_id])
                raise DependencyDagValidationError(
                    code="DAG_CYCLE_DETECTED",
                    message="Dependency DAG contains a cycle: " + ", ".join(cycle_members),
                )

            execution_layers.append(tuple(ready))
            for worker_id in ready:
                topological_order.append(worker_id)
                remaining_workers.remove(worker_id)
            for dependency_ids in remaining_dependencies.values():
                dependency_ids.difference_update(ready)

        return ValidatedDependencyDag(
            worker_ids=tuple(worker.worker_id for worker in workers),
            topological_order=tuple(topological_order),
            execution_layers=tuple(execution_layers),
        )

    def _validate_worker_shape(self, worker: SupervisorWorkerSpec) -> None:
        if worker.worker_id == "":
            raise DependencyDagValidationError(
                code="INVALID_DAG_SCHEMA",
                message="worker_id must not be empty.",
            )
        if worker.task_id == "":
            raise DependencyDagValidationError(
                code="INVALID_DAG_SCHEMA",
                message=f"Worker {worker.worker_id} task_id must not be empty.",
            )
        if worker.branch == "":
            raise DependencyDagValidationError(
                code="INVALID_DAG_SCHEMA",
                message=f"Worker {worker.worker_id} branch must not be empty.",
            )
        if not isinstance(worker.depends_on, tuple):
            raise DependencyDagValidationError(
                code="INVALID_DAG_SCHEMA",
                message=f"Worker {worker.worker_id} depends_on must be a tuple.",
            )
        if not isinstance(worker.consumes, tuple):
            raise DependencyDagValidationError(
                code="INVALID_DAG_SCHEMA",
                message=f"Worker {worker.worker_id} consumes must be a tuple.",
            )
        if not isinstance(worker.produces, tuple):
            raise DependencyDagValidationError(
                code="INVALID_DAG_SCHEMA",
                message=f"Worker {worker.worker_id} produces must be a tuple.",
            )
        for dependency_id in worker.depends_on:
            if dependency_id == "":
                raise DependencyDagValidationError(
                    code="INVALID_DAG_SCHEMA",
                    message=f"Worker {worker.worker_id} contains an empty dependency id.",
                )
        for artifact in worker.produces:
            self._validate_artifact_name(worker_id=worker.worker_id, artifact=artifact)
        for consume in worker.consumes:
            if not isinstance(consume, ArtifactDependency):
                raise DependencyDagValidationError(
                    code="INVALID_DAG_SCHEMA",
                    message=f"Worker {worker.worker_id} contains an invalid consumes entry.",
                )
            if consume.worker_id == "":
                raise DependencyDagValidationError(
                    code="INVALID_DAG_SCHEMA",
                    message=f"Worker {worker.worker_id} consumes from an empty worker_id.",
                )
            self._validate_artifact_name(worker_id=worker.worker_id, artifact=consume.artifact)

    def _validate_artifact_name(self, *, worker_id: str, artifact: str) -> None:
        if artifact == "":
            raise DependencyDagValidationError(
                code="INVALID_DAG_SCHEMA",
                message=f"Worker {worker_id} references an empty artifact name.",
            )
