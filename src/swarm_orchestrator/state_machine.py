from __future__ import annotations

from .models import WorkerEvent, WorkerState


TRANSITIONS: dict[WorkerState, dict[WorkerEvent, WorkerState]] = {
    WorkerState.CREATED: {
        WorkerEvent.REPO_VALIDATED: WorkerState.REPO_VALIDATED,
        WorkerEvent.FAIL: WorkerState.FAILED,
        WorkerEvent.CANCEL: WorkerState.CANCELLED,
    },
    WorkerState.REPO_VALIDATED: {
        WorkerEvent.PREPARE_WORKTREE: WorkerState.WORKTREE_PREPARED,
        WorkerEvent.FAIL: WorkerState.FAILED,
        WorkerEvent.CANCEL: WorkerState.CANCELLED,
    },
    WorkerState.WORKTREE_PREPARED: {
        WorkerEvent.QUEUE: WorkerState.QUEUED,
        WorkerEvent.FAIL: WorkerState.FAILED,
        WorkerEvent.CANCEL: WorkerState.CANCELLED,
    },
    WorkerState.QUEUED: {
        WorkerEvent.START: WorkerState.RUNNING,
        WorkerEvent.FAIL: WorkerState.FAILED,
        WorkerEvent.CANCEL: WorkerState.CANCELLED,
    },
    WorkerState.RUNNING: {
        WorkerEvent.REQUEST_VALIDATION: WorkerState.AWAITING_VALIDATION,
        WorkerEvent.FAIL: WorkerState.FAILED,
        WorkerEvent.CANCEL: WorkerState.CANCELLED,
    },
    WorkerState.AWAITING_VALIDATION: {
        WorkerEvent.VALIDATION_PASSED: WorkerState.COMPLETED,
        WorkerEvent.VALIDATION_FAILED: WorkerState.VALIDATION_FAILED,
        WorkerEvent.FAIL: WorkerState.FAILED,
        WorkerEvent.CANCEL: WorkerState.CANCELLED,
    },
    WorkerState.VALIDATION_FAILED: {
        WorkerEvent.QUEUE: WorkerState.QUEUED,
        WorkerEvent.FAIL: WorkerState.FAILED,
        WorkerEvent.CANCEL: WorkerState.CANCELLED,
    },
    WorkerState.COMPLETED: {},
    WorkerState.FAILED: {},
    WorkerState.CANCELLED: {},
}


def transition(current_state: WorkerState, event: WorkerEvent) -> WorkerState:
    allowed = TRANSITIONS.get(current_state, {})
    if event not in allowed:
        raise ValueError(
            f"Invalid worker lifecycle transition: {current_state.value} -> {event.value}"
        )
    return allowed[event]
