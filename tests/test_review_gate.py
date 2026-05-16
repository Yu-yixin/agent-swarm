from __future__ import annotations

from contextlib import redirect_stdout
import io
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

from swarm_orchestrator.cli import main
from swarm_orchestrator.review_gate import run_dry_run_planner


def init_repo(path: Path) -> None:
    subprocess.run(["git", "init", "-b", "main", path], check=True, capture_output=True, text=True)
    subprocess.run(["git", "-C", path, "config", "user.name", "Test User"], check=True)
    subprocess.run(["git", "-C", path, "config", "user.email", "test@example.com"], check=True)
    subprocess.run(
        ["git", "-C", path, "checkout", "-b", "feature/planner-capability-validation-loop"],
        check=True,
        capture_output=True,
        text=True,
    )


EXAMPLE_REQUEST = """product_request:
  title: conversational task scheduling MVP
  goal: 用户输入一句自然语言任务，系统解析并显示到任务表
  user_story:
    - 用户输入“下午三点复习概率论”
    - 系统生成一个带时间、标签、标题、状态的任务
  must_have:
    - chat input
    - task parsing
    - task table rendering
    - basic tests
  out_of_scope:
    - long term memory
    - health data
    - multi model routing
    - automatic merge
  constraints:
    - no database
    - mock model allowed
    - do not break existing planner shell
  validation:
    commands:
      - npm test
      - npm run build
      - git status --short
    success_conditions:
      - task appears in frontend table
      - task has title tag time status
      - tests pass
      - build passes
      - git status is clean
    failure_conditions:
      - output only works as static mock
      - missing tests
      - dirty git status
  expected_artifacts:
    - planner_plan.yaml
    - planner_score.yaml
    - closeout.md
"""


class ReviewGateTests(unittest.TestCase):
    def test_dry_run_planner_writes_artifacts_and_stops_before_workers(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            repo_path = Path(temp_dir) / "repo"
            repo_path.mkdir()
            init_repo(repo_path)
            request_path = repo_path / "requests" / "product_request.example.yaml"
            request_path.parent.mkdir()
            request_path.write_text(EXAMPLE_REQUEST, encoding="utf-8")

            result = run_dry_run_planner(
                request_path=request_path,
                repo_path=repo_path,
                output_root=repo_path / ".swarm-runs",
                run_id="planner-review-test",
            )

            self.assertTrue(result.planner_plan_path.exists())
            self.assertTrue(result.planner_score_path.exists())
            self.assertTrue(result.review_required_path.exists())
            self.assertFalse((result.run_root / "workers").exists())
            self.assertFalse(result.workers_started)
            self.assertIn(result.verdict, {"ACCEPT", "REVISE"})

    def test_cli_run_supports_dry_run_planner_mode(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            repo_path = Path(temp_dir) / "repo"
            repo_path.mkdir()
            init_repo(repo_path)
            request_path = repo_path / "requests" / "product_request.example.yaml"
            request_path.parent.mkdir()
            request_path.write_text(EXAMPLE_REQUEST, encoding="utf-8")
            output = io.StringIO()
            previous_cwd = Path.cwd()
            try:
                os.chdir(repo_path)
                with redirect_stdout(output):
                    exit_code = main(["run", "--request", str(request_path), "--dry-run-planner", "--run-id", "cli-review-test"])
            finally:
                os.chdir(previous_cwd)

            stdout = output.getvalue()
            self.assertEqual(exit_code, 0, stdout)
            self.assertIn("human_review_required=true", stdout)
            self.assertIn("workers_started=false", stdout)


if __name__ == "__main__":
    unittest.main()
