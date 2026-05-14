from __future__ import annotations

from collections import defaultdict
from datetime import UTC, datetime
import json
from pathlib import Path

from .models import EventRecord, to_jsonable


class StatusMonitor:
    def __init__(self, run_id: str, event_log_path: Path) -> None:
        self._run_id = run_id
        self._event_log_path = event_log_path
        self._event_log_path.parent.mkdir(parents=True, exist_ok=True)
        self._event_log_path.write_text("", encoding="utf-8")
        self._events: list[EventRecord] = []
        self._status_by_worker: dict[str, str] = {}
        self._events_by_worker: dict[str, list[EventRecord]] = defaultdict(list)

    @property
    def event_log_path(self) -> Path:
        return self._event_log_path

    def record(
        self,
        *,
        worker_id: str | None,
        state: str,
        event: str,
        message: str,
        data: dict[str, object] | None = None,
    ) -> EventRecord:
        item = EventRecord(
            timestamp=datetime.now(UTC).isoformat(),
            run_id=self._run_id,
            worker_id=worker_id,
            state=state,
            event=event,
            message=message,
            data=dict(data or {}),
        )
        self._events.append(item)
        if worker_id is not None:
            self._status_by_worker[worker_id] = state
            self._events_by_worker[worker_id].append(item)
        with self._event_log_path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(to_jsonable(item), sort_keys=True) + "\n")
        return item

    def snapshot(self) -> dict[str, str]:
        return dict(self._status_by_worker)

    def events_for(self, worker_id: str) -> list[EventRecord]:
        return list(self._events_by_worker.get(worker_id, []))

    def all_events(self) -> list[EventRecord]:
        return list(self._events)
