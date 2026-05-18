from __future__ import annotations

import tempfile
from pathlib import Path
import unittest
from unittest import mock

import scripts.check_graph_regression as check_graph_regression
import scripts.replan_cognition_graph as replan_cognition_graph
from swarm_orchestrator.cognition_fill import CognitionFillError


class GraphRegressionWrapperTests(unittest.TestCase):
    def test_wrapper_prints_artifact_paths_on_success(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            repo_root = Path(temp_dir)
            payload = {
                "verification": {
                    "no_runtime_graph_pollution": True,
                    "graph_delta_is_explainable": True,
                    "graph_density_growth_is_controlled": True,
                }
            }
            with mock.patch.object(check_graph_regression, "check_graph_regression", return_value=payload) as check_mock:
                with mock.patch("builtins.print") as print_mock:
                    exit_code = check_graph_regression.main(["--repo-root", str(repo_root)])

            self.assertEqual(exit_code, 0)
            check_mock.assert_called_once()
            self.assertEqual(
                [call.args[0] for call in print_mock.call_args_list],
                [
                    repo_root.resolve() / check_graph_regression.GRAPH_REGRESSION_SNAPSHOT_PATH,
                    repo_root.resolve() / check_graph_regression.GRAPH_DELTA_REPORT_PATH,
                ],
            )

    def test_wrapper_returns_non_zero_on_regression_failure(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            repo_root = Path(temp_dir)
            with mock.patch.object(
                check_graph_regression,
                "check_graph_regression",
                side_effect=CognitionFillError("boom"),
            ):
                exit_code = check_graph_regression.main(["--repo-root", str(repo_root)])
            self.assertEqual(exit_code, 1)


class ReplanningWrapperTests(unittest.TestCase):
    def test_wrapper_runs_regression_then_replanning(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            repo_root = Path(temp_dir)
            payload = {
                "verification": {
                    "replanning_is_deterministic": True,
                    "candidate_count_converges": True,
                    "no_infinite_rebatching": True,
                }
            }
            with mock.patch.object(replan_cognition_graph, "check_graph_regression") as regression_mock:
                with mock.patch.object(replan_cognition_graph, "replan_cognition_graph", return_value=payload) as replan_mock:
                    with mock.patch("builtins.print") as print_mock:
                        exit_code = replan_cognition_graph.main(
                            ["--repo-root", str(repo_root), "--trigger", "batch_completed", "--planner-history"]
                        )

            self.assertEqual(exit_code, 0)
            regression_mock.assert_called_once()
            replan_mock.assert_called_once_with(
                repo_root.resolve(),
                trigger="batch_completed",
                executed_batch_id=None,
            )
            print_mock.assert_called_once_with(repo_root.resolve() / replan_cognition_graph.REPLANNING_HISTORY_PATH)

    def test_wrapper_returns_non_zero_when_replanning_fails(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            repo_root = Path(temp_dir)
            with mock.patch.object(
                replan_cognition_graph,
                "check_graph_regression",
                side_effect=CognitionFillError("regression"),
            ):
                exit_code = replan_cognition_graph.main(["--repo-root", str(repo_root)])
            self.assertEqual(exit_code, 1)


if __name__ == "__main__":
    unittest.main()
