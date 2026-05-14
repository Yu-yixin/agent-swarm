from __future__ import annotations

from abc import ABC, abstractmethod

from ..models import LaunchArtifacts, WorkerRuntimeContext, WorkerTask


class WorkerAdapter(ABC):
    @property
    @abstractmethod
    def adapter_id(self) -> str:
        raise NotImplementedError

    @abstractmethod
    def prepare_launch(
        self,
        task: WorkerTask,
        context: WorkerRuntimeContext,
    ) -> LaunchArtifacts:
        raise NotImplementedError

    @abstractmethod
    def launch(
        self,
        task: WorkerTask,
        context: WorkerRuntimeContext,
        artifacts: LaunchArtifacts,
    ) -> LaunchArtifacts:
        raise NotImplementedError


class AdapterRegistry:
    def __init__(self, adapters: list[WorkerAdapter] | None = None) -> None:
        self._adapters = {adapter.adapter_id: adapter for adapter in adapters or []}

    def register(self, adapter: WorkerAdapter) -> None:
        self._adapters[adapter.adapter_id] = adapter

    def get(self, adapter_id: str) -> WorkerAdapter:
        if adapter_id not in self._adapters:
            raise KeyError(f"No worker adapter registered for '{adapter_id}'.")
        return self._adapters[adapter_id]
