from __future__ import annotations

import importlib
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from tests.test_review_gate import EXAMPLE_REQUEST, init_repo


class PackageEntrypointTests(unittest.TestCase):
    def test_package_entrypoint_reexports_cli_main(self) -> None:
        module = importlib.import_module("swarm_orchestrator.__main__")
        cli_module = importlib.import_module("swarm_orchestrator.cli")

        self.assertIs(module.main, cli_module.main)

    def test_package_entrypoint_runs_dry_run_planner_and_writes_artifacts(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            temp_root = Path(temp_dir)
            repo_path = temp_root / "repo"
            repo_path.mkdir()
            init_repo(repo_path)
            request_path = repo_path / "requests" / "product_request.example.yaml"
            request_path.parent.mkdir()
            request_path.write_text(EXAMPLE_REQUEST, encoding="utf-8")

            env = dict(os.environ)
            env["PYTHONPATH"] = str((Path(__file__).resolve().parents[1] / "src").resolve())
            result = subprocess.run(
                [
                    sys.executable,
                    "-m",
                    "swarm_orchestrator",
                    "run",
                    "--request",
                    str(request_path),
                    "--dry-run-planner",
                    "--run-id",
                    "package-entrypoint-test",
                ],
                cwd=repo_path,
                env=env,
                check=False,
                capture_output=True,
                text=True,
            )

            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertIn("human_review_required=true", result.stdout)
            self.assertIn("workers_started=false", result.stdout)
            self.assertTrue((repo_path / ".swarm-runs" / "package-entrypoint-test" / "planner_plan.yaml").exists())
            self.assertTrue((repo_path / ".swarm-runs" / "package-entrypoint-test" / "planner_score.yaml").exists())
            self.assertTrue((repo_path / ".swarm-runs" / "package-entrypoint-test" / "review_required.yaml").exists())
            self.assertFalse((repo_path / ".swarm-runs" / "package-entrypoint-test" / "workers").exists())


if __name__ == "__main__":
    unittest.main()
