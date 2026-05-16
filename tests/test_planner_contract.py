from __future__ import annotations

import unittest

from swarm_orchestrator.planner_contract import generate_planner_plan, validate_planner_plan
from swarm_orchestrator.product_request import ProductRequest, ProductRequestValidation


def sample_request() -> ProductRequest:
    return ProductRequest(
        title="Conversational Task Scheduling MVP",
        goal="Parse a natural-language task and show it in a task table.",
        user_story=("User enters 'review probability at 3pm'.",),
        must_have=("chat input", "task parsing", "task table rendering", "basic tests"),
        out_of_scope=("automatic merge", "long term memory"),
        constraints=("no database", "mock model allowed"),
        validation=ProductRequestValidation(
            commands=("npm test", "npm run build", "git status --short"),
            success_conditions=(
                "The new task appears in the frontend table.",
                "Tests pass.",
                "Build passes.",
            ),
            failure_conditions=("Tests fail.", "Build fails."),
        ),
        expected_artifacts=("planner_plan.yaml", "planner_score.yaml", "closeout.md"),
    )


class PlannerContractTests(unittest.TestCase):
    def test_generated_plan_satisfies_contract(self) -> None:
        report = validate_planner_plan(generate_planner_plan(sample_request(), branch_name="feature/conversational-task"))
        self.assertTrue(report.valid, report.errors)

    def test_rejects_overlapping_non_test_file_ownership(self) -> None:
        payload = generate_planner_plan(sample_request(), branch_name="feature/conversational-task")
        tasks = payload["planner_plan"]["implementation_plan"]["tasks"]
        tasks[1]["files_allowed"] = ["src/chat_input/"]

        report = validate_planner_plan(payload)

        self.assertFalse(report.valid)
        self.assertTrue(any("ownership overlaps" in error for error in report.errors))

    def test_rejects_vague_commit_message_and_missing_git_status(self) -> None:
        payload = generate_planner_plan(sample_request(), branch_name="feature/conversational-task")
        payload["planner_plan"]["commit_plan"][0]["message"] = "misc"
        payload["planner_plan"]["final_validation"]["commands"] = ["npm test"]

        report = validate_planner_plan(payload)

        self.assertFalse(report.valid)
        self.assertTrue(any("must include 'git status --short'" in error for error in report.errors))
        self.assertTrue(any("message must be specific" in error for error in report.errors))


if __name__ == "__main__":
    unittest.main()
