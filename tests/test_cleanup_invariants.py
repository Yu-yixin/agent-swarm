from __future__ import annotations

import tempfile
from pathlib import Path
import unittest

from swarm_orchestrator.runtime import RealCodexWorkerRequest, RealCodexWorkerValidationRunner, RuntimeFailureCode

from tests.runtime_test_support import SimulatedRuntime, init_repo


class CleanupInvariantTests(unittest.TestCase):
    def test_cleanup_leaves_no_worktree_prompt_auth_or_tmp_leftovers(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            repo_path = root / "repo"
            init_repo(repo_path)

            runner = RealCodexWorkerValidationRunner(runtime=SimulatedRuntime())
            result = runner.run(
                RealCodexWorkerRequest(
                    repo_path=repo_path,
                    base_branch="main",
                    docker_image="agent-swarm-codex-runtime:local",
                    output_root=root / "runs",
                    prompt="OK",
                )
            )

            self.assertTrue(result.ok)
            self.assertEqual(result.cleanup.docker_ps_output, "")
            self.assertFalse(result.cleanup.worktree_exists_after_cleanup)
            self.assertFalse(result.cleanup.prompt_file_exists_after_cleanup)
            self.assertFalse(result.cleanup.auth_home_exists_after_cleanup)
            self.assertEqual(result.cleanup.tmp_files_output, "")

    def test_cleanup_leak_is_reported_as_failure(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            repo_path = root / "repo"
            init_repo(repo_path)

            runner = RealCodexWorkerValidationRunner(runtime=SimulatedRuntime(leak_prompt=True))
            result = runner.run(
                RealCodexWorkerRequest(
                    repo_path=repo_path,
                    base_branch="main",
                    docker_image="agent-swarm-codex-runtime:local",
                    output_root=root / "runs",
                    prompt="OK",
                )
            )

            self.assertFalse(result.ok)
            self.assertEqual(result.failure_code, RuntimeFailureCode.CONTAINER_FAILURE)
            self.assertTrue(result.cleanup.prompt_file_exists_after_cleanup)


if __name__ == "__main__":
    unittest.main()
