from __future__ import annotations

import subprocess
import tempfile
from pathlib import Path
import unittest

from swarm_orchestrator.runtime import (
    MultiWorkerSupervisorRequest,
    MultiWorkerSupervisorRunner,
    RealCodexWorkerValidationRunner,
    parse_yaml_mapping,
)

from tests.runtime_test_support import MainBranchAdvanceRuntime, init_repo
from tests.test_multi_worker_supervisor import build_worker_specs


class RuntimeFreezeTests(unittest.TestCase):
    def test_workers_stay_on_frozen_base_ref_after_base_branch_moves(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            repo_path = root / "repo"
            init_repo(repo_path)
            initial_head = self._git_stdout(repo_path, "rev-parse", "main")

            runner = MultiWorkerSupervisorRunner(
                worker_runner_factory=lambda _spec: RealCodexWorkerValidationRunner(runtime=MainBranchAdvanceRuntime())
            )
            result = runner.run(
                MultiWorkerSupervisorRequest(
                    repo_path=repo_path,
                    base_branch="main",
                    docker_image="agent-swarm-codex-runtime:local",
                    output_root=root / "runs",
                    final_gate_path=root / "reports" / "runtime" / "final_gate.yaml",
                    run_id="runtime_freeze_validation",
                    workers=build_worker_specs(),
                    parallel_execution=False,
                )
            )

            self.assertTrue(result.passed)
            self.assertEqual(result.frozen_base_ref, initial_head)
            self.assertEqual(result.workers["W01"].worker_head_sha, initial_head)
            self.assertEqual(result.workers["W02"].worker_head_sha, initial_head)
            self.assertEqual(result.workers["W03"].worker_head_sha, initial_head)
            self.assertNotEqual(self._git_stdout(repo_path, "rev-parse", "main"), initial_head)

            run_state = parse_yaml_mapping(result.run_state_path.read_text(encoding="utf-8"))
            self.assertEqual(run_state["frozen_base_ref"], initial_head)

    def _git_stdout(self, repo_path: Path, *parts: str) -> str:
        return subprocess.run(
            ["git", "-C", repo_path, *parts],
            check=True,
            capture_output=True,
            text=True,
        ).stdout.strip()


if __name__ == "__main__":
    unittest.main()
