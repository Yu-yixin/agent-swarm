from __future__ import annotations

import tempfile
from pathlib import Path
import unittest
from unittest import mock

import scripts.run_cognition_batch as run_cognition_batch


class CognitionBatchRunnerWrapperTests(unittest.TestCase):
    def test_wrapper_executes_shared_batch_runner(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            repo_root = Path(temp_dir)
            result_payload = {"completed": True}
            with mock.patch.object(run_cognition_batch, "run_cognition_batch", return_value=result_payload) as run_mock:
                with mock.patch("builtins.print") as print_mock:
                    exit_code = run_cognition_batch.main(["--repo-root", str(repo_root), "--batch-id", "batch-01", "--all"])

            self.assertEqual(exit_code, 0)
            run_mock.assert_called_once_with(repo_root.resolve(), batch_id="batch-01", run_all=True)
            print_mock.assert_called_once_with(repo_root.resolve() / run_cognition_batch.BATCH_RUN_RESULT_PATH)

    def test_wrapper_returns_non_zero_when_no_batch_completed(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            repo_root = Path(temp_dir)
            with mock.patch.object(run_cognition_batch, "run_cognition_batch", return_value={"completed": False}):
                exit_code = run_cognition_batch.main(["--repo-root", str(repo_root)])
            self.assertEqual(exit_code, 1)


if __name__ == "__main__":
    unittest.main()
