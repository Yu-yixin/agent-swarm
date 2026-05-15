from __future__ import annotations

import json
import tempfile
from pathlib import Path
import unittest

from swarm_orchestrator.runtime import (
    MultiWorkerSupervisorRequest,
    MultiWorkerSupervisorRunner,
    RealCodexWorkerValidationRunner,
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


class MultiWorkerContractTests(unittest.TestCase):
    def test_successful_run_writes_expected_final_gate_contract(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            repo_path = root / "repo"
            init_repo(repo_path)

            runner = MultiWorkerSupervisorRunner(
                worker_runner_factory=lambda _spec: RealCodexWorkerValidationRunner(runtime=SimulatedRuntime())
            )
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

            self.assertTrue(result.passed)
            self.assertEqual(result.worker_count, 3)
            self.assertEqual(result.success_count, 3)
            self.assertEqual(result.failure_count, 0)

            final_gate_text = result.final_gate_path.read_text(encoding="utf-8")
            self.assertIn("schema_version: v1", final_gate_text)
            self.assertIn("run_id: multi_worker_validation", final_gate_text)
            self.assertIn("passed: true", final_gate_text)
            self.assertIn("type: reactor_digest", final_gate_text)
            self.assertIn("worker_count: 3", final_gate_text)
            self.assertIn("success_count: 3", final_gate_text)
            self.assertIn("failure_count: 0", final_gate_text)
            self.assertIn("blocking_failures: []", final_gate_text)

    def test_supervisor_result_tracks_isolated_branches_and_artifacts(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            repo_path = root / "repo"
            init_repo(repo_path)

            runner = MultiWorkerSupervisorRunner(
                worker_runner_factory=lambda _spec: RealCodexWorkerValidationRunner(runtime=SimulatedRuntime())
            )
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
            payload = json.loads(result.supervisor_result_path.read_text(encoding="utf-8"))

            artifact_paths = [payload["workers"][worker_id]["artifact_path"] for worker_id in ("W01", "W02", "W03")]
            branches = [payload["workers"][worker_id]["worker_branch"] for worker_id in ("W01", "W02", "W03")]

            self.assertEqual(len(set(artifact_paths)), 3)
            self.assertEqual(len(set(branches)), 3)


if __name__ == "__main__":
    unittest.main()
