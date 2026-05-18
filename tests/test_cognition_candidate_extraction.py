from __future__ import annotations

import tempfile
from pathlib import Path
import unittest
from unittest import mock

import scripts.extract_cognition_candidates as extract_cognition_candidates


class CognitionCandidateExtractionWrapperTests(unittest.TestCase):
    def test_wrapper_writes_both_candidate_outputs(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            repo_root = Path(temp_dir)
            reports_dir = repo_root / "reports" / "cognition"
            reports_dir.mkdir(parents=True, exist_ok=True)
            candidate_path = reports_dir / "candidate_concepts.yaml"
            snapshot_path = reports_dir / "reference_graph_snapshot.json"

            with mock.patch.object(
                extract_cognition_candidates,
                "write_candidate_outputs",
                return_value=(candidate_path, snapshot_path),
            ) as write_mock:
                with mock.patch("builtins.print") as print_mock:
                    exit_code = extract_cognition_candidates.main(["--repo-root", str(repo_root)])

            self.assertEqual(exit_code, 0)
            write_mock.assert_called_once_with(repo_root.resolve())
            self.assertEqual(
                [call.args[0] for call in print_mock.call_args_list],
                [
                    f"candidate_concepts: {candidate_path}",
                    f"reference_graph_snapshot: {snapshot_path}",
                ],
            )


if __name__ == "__main__":
    unittest.main()
