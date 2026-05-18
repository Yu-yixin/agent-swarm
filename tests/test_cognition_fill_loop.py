from __future__ import annotations

import subprocess
import tempfile
from pathlib import Path
import unittest
from unittest import mock

from swarm_orchestrator.cognition_fill import (
    NOTE_SPECS,
    render_note_markdown,
    run_cognition_batch,
    update_missing_note_inventory,
)
from swarm_orchestrator.runtime.yamlish import dump_yaml, parse_yaml_mapping


class CognitionFillLoopTests(unittest.TestCase):
    def test_rendered_note_contains_required_sections(self) -> None:
        repo_root = Path(__file__).resolve().parents[1]
        markdown = render_note_markdown(repo_root, "恢复规划器")

        self.assertIn("# 恢复规划器", markdown)
        self.assertIn("## Validation", markdown)
        self.assertIn("## Runtime Source References", markdown)
        self.assertIn("docs/runtime/failure_recovery_contract.md", markdown)
        self.assertNotIn("[[", markdown)

    def test_update_missing_inventory_marks_created_notes_resolved(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            repo_root = Path(temp_dir)
            reports_dir = repo_root / "reports" / "cognition"
            reports_dir.mkdir(parents=True, exist_ok=True)
            inventory_path = reports_dir / "missing_note_inventory.yaml"
            inventory_path.write_text(
                "\n".join(
                    [
                        "scan_summary:",
                        "  resolved_on_current_branch: []",
                        "entries:",
                        "  - target: 工作树隔离不变量",
                        "    note_exists: false",
                        "    fill_required: true",
                    ]
                )
                + "\n",
                encoding="utf-8",
            )

            update_missing_note_inventory(repo_root, ["工作树隔离不变量"])
            payload = parse_yaml_mapping(inventory_path.read_text(encoding="utf-8"))

            self.assertTrue(payload["entries"][0]["note_exists"])
            self.assertFalse(payload["entries"][0]["fill_required"])
            self.assertIn("工作树隔离不变量", payload["scan_summary"]["resolved_on_current_branch"])

    def test_batch_run_creates_notes_and_records_success(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            repo_root = Path(temp_dir)
            self._write_plan(repo_root, ["工作树隔离不变量"])
            self._write_inventory(repo_root, ["工作树隔离不变量"])

            regression_payload = {
                "verification": {
                    "no_runtime_graph_pollution": True,
                    "graph_delta_is_explainable": True,
                    "graph_density_growth_is_controlled": True,
                }
            }
            replanning_payload = {
                "history": [
                    {
                        "after": {
                            "remaining_targets": 0,
                            "batch_count": 0,
                        }
                    }
                ]
            }
            with mock.patch("swarm_orchestrator.cognition_fill.run_governance_validator") as validator_mock:
                validator_mock.return_value = subprocess.CompletedProcess(args=["bash"], returncode=0, stdout="", stderr="")
                with mock.patch("swarm_orchestrator.cognition_fill.check_graph_regression", return_value=regression_payload):
                    with mock.patch("swarm_orchestrator.cognition_fill.replan_cognition_graph", return_value=replanning_payload):
                        payload = run_cognition_batch(repo_root)

            note_path = repo_root / NOTE_SPECS["工作树隔离不变量"].relative_path
            self.assertTrue(note_path.exists())
            self.assertTrue(payload["completed"])
            result_path = repo_root / "reports" / "cognition" / "batch_run_result.yaml"
            self.assertTrue(result_path.exists())
            result_payload = parse_yaml_mapping(result_path.read_text(encoding="utf-8"))
            self.assertEqual(result_payload["executed_batches"][0]["status"], "success")

    def test_batch_run_rolls_back_created_note_on_validator_failure(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            repo_root = Path(temp_dir)
            self._write_plan(repo_root, ["工作树隔离不变量"])
            self._write_inventory(repo_root, ["工作树隔离不变量"])

            with mock.patch("swarm_orchestrator.cognition_fill.run_governance_validator") as validator_mock:
                validator_mock.return_value = subprocess.CompletedProcess(args=["bash"], returncode=1, stdout="", stderr="")
                with self.assertRaises(Exception):
                    run_cognition_batch(repo_root)

            note_path = repo_root / NOTE_SPECS["工作树隔离不变量"].relative_path
            self.assertFalse(note_path.exists())

    def _write_plan(self, repo_root: Path, notes: list[str]) -> None:
        path = repo_root / "reports" / "cognition" / "auto_note_plan.yaml"
        path.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "project": {"name": "automatic-cognition-note-planner-v1", "generated_on": "2026-05-18"},
            "constraints": {
                "max_notes_per_batch": 5,
                "semantic_domain_mixing": "forbidden",
                "runtime_boundary_crossing": "forbidden",
                "governance_validator_required": True,
            },
            "batches": [
                {
                    "id": "batch-01",
                    "semantic_domain": "governance",
                    "governance_validator_required": True,
                    "notes": notes,
                    "priority_levels": ["P2" for _ in notes],
                    "validation_commands": ["python scripts/extract_cognition_candidates.py"],
                }
            ],
            "excluded": [],
            "verification": {
                "batches_generated": True,
                "no_batch_exceeds_limit": True,
                "runtime_source_not_selected": True,
            },
        }
        path.write_text(dump_yaml(payload), encoding="utf-8")

    def _write_inventory(self, repo_root: Path, notes: list[str]) -> None:
        path = repo_root / "reports" / "cognition" / "missing_note_inventory.yaml"
        path.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "scan_summary": {
                "resolved_on_current_branch": [],
            },
            "entries": [
                {
                    "target": note,
                    "note_exists": False,
                    "fill_required": True,
                }
                for note in notes
            ],
        }
        path.write_text(dump_yaml(payload), encoding="utf-8")


if __name__ == "__main__":
    unittest.main()
