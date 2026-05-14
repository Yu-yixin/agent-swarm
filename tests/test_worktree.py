from __future__ import annotations

import subprocess
import tempfile
from pathlib import Path
import unittest

from swarm_orchestrator.models import OrchestrationSpec, WorkerTask
from swarm_orchestrator.worktree import GitDisciplineError, WorktreeManager


def init_repo(path: Path) -> None:
    subprocess.run(["git", "init", "-b", "main", path], check=True, capture_output=True, text=True)
    subprocess.run(["git", "-C", path, "config", "user.name", "Test User"], check=True)
    subprocess.run(["git", "-C", path, "config", "user.email", "test@example.com"], check=True)
    (path / "README.md").write_text("hello\n", encoding="utf-8")
    subprocess.run(["git", "-C", path, "add", "."], check=True)
    subprocess.run(["git", "-C", path, "commit", "-m", "init"], check=True, capture_output=True, text=True)


class WorktreeManagerTests(unittest.TestCase):
    def test_ensure_repo_ready_rejects_dirty_repo(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            repo_path = Path(temp_dir) / "repo"
            init_repo(repo_path)
            (repo_path / "README.md").write_text("dirty\n", encoding="utf-8")

            spec = OrchestrationSpec(
                run_id="dirty-check",
                repo_path=repo_path,
                base_branch="main",
                workers=(WorkerTask(task_id="worker-a", title="A", prompt="do a"),),
            )

            with self.assertRaises(GitDisciplineError):
                WorktreeManager().ensure_repo_ready(spec)

    def test_prepare_and_cleanup_worktree(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            repo_path = root / "repo"
            output_root = root / "runs"
            init_repo(repo_path)

            worker = WorkerTask(task_id="worker-a", title="A", prompt="do a")
            spec = OrchestrationSpec(
                run_id="real-run",
                repo_path=repo_path,
                base_branch="main",
                workers=(worker,),
                output_root=output_root,
            )

            manager = WorktreeManager()
            manager.ensure_repo_ready(spec)
            plan = manager.prepare_worktree(spec, worker)

            self.assertTrue(plan.created)
            self.assertTrue(plan.worktree_path.exists())

            cleaned = manager.cleanup_worktree(spec, plan)
            self.assertTrue(cleaned)
            self.assertFalse(plan.worktree_path.exists())


if __name__ == "__main__":
    unittest.main()
