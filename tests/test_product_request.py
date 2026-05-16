from __future__ import annotations

from pathlib import Path
import tempfile
import unittest

from swarm_orchestrator.product_request import ProductRequestError, load_product_request, parse_product_request
from swarm_orchestrator.runtime.yamlish import dump_yaml


class ProductRequestTests(unittest.TestCase):
    def test_parse_valid_product_request(self) -> None:
        payload = {
            "product_request": {
                "title": "Conversational Task Scheduling MVP",
                "goal": "Parse natural language into a visible task.",
                "user_story": ["User enters a task in chat."],
                "must_have": ["chat input", "task parsing", "basic tests"],
                "out_of_scope": ["automatic merge"],
                "constraints": ["no database"],
                "validation": {
                    "commands": ["npm test", "git status --short"],
                    "success_conditions": ["Tests pass.", "git status --short produces no output."],
                    "failure_conditions": ["Tests fail."],
                },
                "expected_artifacts": ["planner_plan.yaml", "planner_score.yaml"],
            }
        }

        request = parse_product_request(payload)

        self.assertEqual(request.title, "Conversational Task Scheduling MVP")
        self.assertEqual(request.must_have[0], "chat input")
        self.assertEqual(request.slug, "conversational-task-scheduling-mvp")

    def test_load_product_request_from_yaml_file(self) -> None:
        payload = {
            "product_request": {
                "title": "Small Planner Request",
                "goal": "Produce a reviewable implementation plan.",
                "user_story": ["A reviewer inspects the plan before work starts."],
                "must_have": ["structured plan"],
                "out_of_scope": ["auto merge"],
                "constraints": ["keep git clean"],
                "validation": {
                    "commands": ["python -m pytest", "git status --short"],
                    "success_conditions": ["Tests pass.", "git status --short produces no output."],
                    "failure_conditions": ["Tests fail."],
                },
                "expected_artifacts": ["planner_plan.yaml"],
            }
        }
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "product_request.yaml"
            path.write_text(dump_yaml(payload), encoding="utf-8")

            request = load_product_request(path)

            self.assertEqual(request.goal, "Produce a reviewable implementation plan.")

    def test_rejects_missing_required_sections(self) -> None:
        with self.assertRaises(ProductRequestError):
            parse_product_request({"product_request": {"title": "Only title"}}, source="invalid")


if __name__ == "__main__":
    unittest.main()
