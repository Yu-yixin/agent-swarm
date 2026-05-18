from __future__ import annotations

from pathlib import Path
import unittest

from swarm_orchestrator.cognition_planner import (
    build_candidate_concepts,
    classify_graph_eligibility,
    plan_note_batches,
    score_note_priority,
)


REPO_ROOT = Path(__file__).resolve().parents[1]


class CognitionPlannerPipelineTests(unittest.TestCase):
    def test_candidate_extraction_includes_missing_and_non_graph_inventory_targets(self) -> None:
        payload = build_candidate_concepts(REPO_ROOT)
        by_name = {entry["name"]: entry for entry in payload["candidates"]}

        self.assertIn("工作树隔离不变量", by_name)
        self.assertIn("src/*", by_name)
        self.assertFalse(by_name["src/*"]["graph_eligible"])
        self.assertFalse(by_name["src/*"]["existing_note"])

    def test_classifier_never_upgrades_runtime_sources(self) -> None:
        payload = classify_graph_eligibility(REPO_ROOT)
        by_name = {entry["name"]: entry for entry in payload["entries"]}

        self.assertEqual(by_name["src/*"]["classification"], "plain_source_reference")
        self.assertEqual(by_name["reports/runtime/*"]["classification"], "plain_source_reference")
        self.assertTrue(payload["verification"]["no_runtime_source_classified_create_note"])

    def test_priority_scoring_penalizes_non_graph_sources(self) -> None:
        payload = score_note_priority(REPO_ROOT)
        by_name = {entry["name"]: entry for entry in payload["entries"]}

        self.assertLess(by_name["src/*"]["priority_score"], 0)
        self.assertIn(by_name["工作树隔离不变量"]["priority_level"], {"P0", "P1", "P2"})
        self.assertTrue(payload["verification"]["runtime_sources_have_negative_score"])

    def test_batch_plan_respects_limits_and_selects_missing_graph_nodes(self) -> None:
        payload = plan_note_batches(REPO_ROOT)

        self.assertTrue(payload["verification"]["no_batch_exceeds_limit"])
        self.assertTrue(payload["verification"]["runtime_source_not_selected"])
        if payload["batches"]:
            self.assertTrue(any(batch["notes"] for batch in payload["batches"]))
            self.assertTrue(
                any("工作树隔离不变量" in batch["notes"] or "恢复规划器" in batch["notes"] for batch in payload["batches"])
            )
        else:
            excluded = {entry["name"]: entry["reason"] for entry in payload["excluded"]}
            self.assertEqual(excluded["工作树隔离不变量"], "note_already_exists")
            self.assertEqual(excluded["确定性失败码不变量"], "note_already_exists")
            self.assertEqual(excluded["恢复规划器"], "note_already_exists")


if __name__ == "__main__":
    unittest.main()
