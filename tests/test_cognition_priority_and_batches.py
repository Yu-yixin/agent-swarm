from __future__ import annotations

import tempfile
from pathlib import Path
import unittest
from unittest import mock

import scripts.plan_note_batches as plan_note_batches
import scripts.score_note_priority as score_note_priority


class CognitionPriorityAndBatchWrapperTests(unittest.TestCase):
    def test_score_wrapper_writes_priority_report(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            repo_root = Path(temp_dir)
            output_path = repo_root / "reports" / "cognition" / "note_priority_scores.yaml"
            output_path.parent.mkdir(parents=True, exist_ok=True)

            with mock.patch.object(score_note_priority, "write_priority_output", return_value=output_path) as write_mock:
                with mock.patch("builtins.print") as print_mock:
                    exit_code = score_note_priority.main([])

            self.assertEqual(exit_code, 0)
            write_mock.assert_called_once_with(Path(score_note_priority.REPO_ROOT).resolve())
            print_mock.assert_called_once_with(output_path)

    def test_batch_wrapper_writes_batch_plan(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            repo_root = Path(temp_dir)
            output_path = repo_root / "reports" / "cognition" / "auto_note_plan.yaml"
            output_path.parent.mkdir(parents=True, exist_ok=True)

            with mock.patch.object(plan_note_batches, "write_batch_output", return_value=output_path) as write_mock:
                with mock.patch.object(plan_note_batches, "write_priority_output") as refresh_mock:
                    with mock.patch("builtins.print") as print_mock:
                        exit_code = plan_note_batches.main([])

            self.assertEqual(exit_code, 0)
            refresh_mock.assert_called_once_with(Path(plan_note_batches.REPO_ROOT).resolve())
            write_mock.assert_called_once_with(Path(plan_note_batches.REPO_ROOT).resolve())
            print_mock.assert_called_once_with(output_path)


if __name__ == "__main__":
    unittest.main()
