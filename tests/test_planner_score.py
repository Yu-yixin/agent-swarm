from __future__ import annotations

import unittest

from swarm_orchestrator.planner_contract import generate_planner_plan
from swarm_orchestrator.planner_score import generate_planner_score
from tests.test_planner_contract import sample_request


class PlannerScoreTests(unittest.TestCase):
    def test_generated_plan_scores_as_acceptable(self) -> None:
        score = generate_planner_score(sample_request(), generate_planner_plan(sample_request(), branch_name="feature/conversational-task"))

        self.assertIn(score["planner_score"]["verdict"], {"ACCEPT", "REVISE"})
        self.assertEqual(score["planner_score"]["goal_alignment"]["status"], "PASS")
        self.assertEqual(score["planner_score"]["validation_quality"]["status"], "PASS")

    def test_missing_git_status_forces_reject(self) -> None:
        payload = generate_planner_plan(sample_request(), branch_name="feature/conversational-task")
        payload["planner_plan"]["final_validation"]["commands"] = ["npm test", "npm run build"]

        score = generate_planner_score(sample_request(), payload)

        self.assertEqual(score["planner_score"]["validation_quality"]["status"], "FAIL")
        self.assertEqual(score["planner_score"]["verdict"], "REJECT")


if __name__ == "__main__":
    unittest.main()
