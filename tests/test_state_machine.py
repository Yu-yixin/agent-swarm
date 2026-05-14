from __future__ import annotations

import unittest

from swarm_orchestrator.models import WorkerEvent, WorkerState
from swarm_orchestrator.state_machine import transition


class WorkerStateMachineTests(unittest.TestCase):
    def test_happy_path_transitions(self) -> None:
        state = WorkerState.CREATED
        for event, expected in (
            (WorkerEvent.REPO_VALIDATED, WorkerState.REPO_VALIDATED),
            (WorkerEvent.PREPARE_WORKTREE, WorkerState.WORKTREE_PREPARED),
            (WorkerEvent.QUEUE, WorkerState.QUEUED),
            (WorkerEvent.START, WorkerState.RUNNING),
            (WorkerEvent.REQUEST_VALIDATION, WorkerState.AWAITING_VALIDATION),
            (WorkerEvent.VALIDATION_PASSED, WorkerState.COMPLETED),
        ):
            state = transition(state, event)
            self.assertEqual(state, expected)

    def test_invalid_transition_raises(self) -> None:
        with self.assertRaises(ValueError):
            transition(WorkerState.CREATED, WorkerEvent.START)


if __name__ == "__main__":
    unittest.main()
