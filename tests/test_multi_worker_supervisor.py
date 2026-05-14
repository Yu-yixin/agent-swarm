from __future__ import annotations

import subprocess
import tempfile
from pathlib import Path
import unittest

from swarm_orchestrator.runtime import (
    MultiWorkerSupervisorRequest,
    MultiWorkerSupervisorRunner,
    RealCodexWorkerValidationRunner,
    RuntimeFailureCode,
    SupervisorWorkerSpec,
)

from tests.runtime_test_support import SimulatedRuntime, init_repo


def build_worker_specs() -> list[SupervisorWorkerSpec]:
    prompt = "Reply with exactly OK and nothing else."
    return [
        SupervisorWorkerSpec(
            worker_id="W01",
            task_id="hello_a",
            branch="worker/W01-hello-a",
            prompt=prompt,
        ),
        SupervisorWorkerSpec(
            worker_id="W02",
            task_id="hello_b",
            branch="worker/W02-hello-b",
            prompt=prompt,
        ),
        SupervisorWorkerSpec(
            worker_id="W03",
            task_id="hello_c",
            branch="worker/W03-hello-c",
            prompt=prompt,
        ),
    ]


class MultiWorkerSupervisorTests(unittest.TestCase):
    def test_three_workers_succeed_and_cleanup_is_clean(self) -> None:
        result, repo_path = self._run_with_scenarios({})

        self.assertTrue(result.passed)
        self.assertTrue(result.cleanup.git_status_clean)
        self.assertFalse(result.cleanup.orphan_worktrees)
        self.assertFalse(result.cleanup.temp_prompt_files)
        status_output = subprocess.run(
            ["git", "-C", repo_path, "status", "--short", "--untracked-files=all"],
            check=True,
            capture_output=True,
            text=True,
        ).stdout
        self.assertEqual(status_output, "")

    def test_missing_artifact_marks_final_gate_failed(self) -> None:
        result, _repo_path = self._run_with_scenarios({"W02": "missing_artifact"})

        self.assertFalse(result.passed)
        self.assertEqual(result.failure_count, 1)
        self.assertEqual(result.workers["W02"].failure_code, RuntimeFailureCode.ARTIFACT_MISSING.value)

    def test_nonzero_codex_exit_marks_final_gate_failed(self) -> None:
        result, _repo_path = self._run_with_scenarios({"W03": "codex_failure"})

        self.assertFalse(result.passed)
        self.assertEqual(result.failure_count, 1)
        self.assertEqual(result.workers["W03"].failure_code, RuntimeFailureCode.CODEX_EXEC_FAILURE.value)

    def _run_with_scenarios(self, scenarios: dict[str, str]):
        temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(temp_dir.cleanup)
        root = Path(temp_dir.name)
        repo_path = root / "repo"
        init_repo(repo_path)

        def factory(spec: SupervisorWorkerSpec) -> RealCodexWorkerValidationRunner:
            return RealCodexWorkerValidationRunner(
                runtime=SimulatedRuntime(scenario=scenarios.get(spec.worker_id, "success"))
            )

        runner = MultiWorkerSupervisorRunner(worker_runner_factory=factory)
        result = runner.run(
            MultiWorkerSupervisorRequest(
                repo_path=repo_path,
                base_branch="main",
                docker_image="agent-swarm-codex-runtime:local",
                output_root=root / "runs",
                final_gate_path=root / "reports" / "runtime" / "final_gate.yaml",
                run_id="multi_worker_validation",
                workers=build_worker_specs(),
            )
        )
        return result, repo_path


if __name__ == "__main__":
    unittest.main()
