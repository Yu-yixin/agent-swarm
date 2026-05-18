from __future__ import annotations

import tempfile
from pathlib import Path
import unittest
from unittest import mock

import scripts.classify_graph_eligibility as classify_graph_eligibility


class GraphEligibilityClassifierWrapperTests(unittest.TestCase):
    def test_wrapper_writes_report_and_prints_summary(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            repo_root = Path(temp_dir)
            output_path = repo_root / "reports" / "cognition" / "graph_eligibility_report.yaml"
            output_path.parent.mkdir(parents=True, exist_ok=True)
            output_path.write_text(
                "\n".join(
                    [
                        "summary:",
                        "  create_note_count: 3",
                        "  plain_source_reference_count: 4",
                        "  ignore_count: 5",
                        "  needs_human_review_count: 1",
                    ]
                )
                + "\n",
                encoding="utf-8",
            )

            with mock.patch.object(
                classify_graph_eligibility, "write_classification_output", return_value=output_path
            ) as write_mock:
                with mock.patch("builtins.print") as print_mock:
                    exit_code = classify_graph_eligibility.main(["--repo-root", str(repo_root)])

            self.assertEqual(exit_code, 0)
            write_mock.assert_called_once_with(repo_root.resolve())
            print_mock.assert_called_once()
            printed_text = print_mock.call_args.args[0]
            self.assertIn("create_note=3", printed_text)
            self.assertIn("plain_source_reference=4", printed_text)
            self.assertIn("ignore=5", printed_text)
            self.assertIn("needs_human_review=1", printed_text)


if __name__ == "__main__":
    unittest.main()
