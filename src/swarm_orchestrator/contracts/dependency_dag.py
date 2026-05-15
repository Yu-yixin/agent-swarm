from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True, slots=True)
class ArtifactDependency:
    worker_id: str
    artifact: str

    def as_mapping(self) -> dict[str, str]:
        return {
            "worker_id": self.worker_id,
            "artifact": self.artifact,
        }


@dataclass(slots=True)
class SupervisorWorkerSpec:
    worker_id: str
    task_id: str
    branch: str
    prompt: str
    expected_artifact: str = "agent_result.yaml"
    worker_dirname: str | None = None
    depends_on: tuple[str, ...] = ()
    consumes: tuple[ArtifactDependency, ...] = ()
    produces: tuple[str, ...] = field(default_factory=tuple)

    def resolved_worker_dirname(self) -> str:
        if self.worker_dirname is not None:
            return self.worker_dirname
        normalized = self.task_id.replace("_", "-").replace("/", "-")
        return f"{self.worker_id.lower()}-{normalized}"
