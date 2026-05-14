from __future__ import annotations

import json
import tempfile
from pathlib import Path
import unittest

from swarm_orchestrator.runtime import RealCodexWorkerRequest, RealCodexWorkerValidationRunner, RuntimeFailureCode

from tests.runtime_test_support import SimulatedRuntime, init_repo, read_lifecycle_events


class RuntimeContractTests(unittest.TestCase):
    def test_success_result_contains_required_contract_fields(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            repo_path = root / "repo"
            init_repo(repo_path)

            request = RealCodexWorkerRequest(
                repo_path=repo_path,
                base_branch="main",
                docker_image="agent-swarm-codex-runtime:local",
                output_root=root / "runs",
                prompt="OK",
            )
            result = RealCodexWorkerValidationRunner(runtime=SimulatedRuntime()).run(request)
            payload = json.loads(result.validation_report_path.read_text(encoding="utf-8"))

            self.assertTrue(payload["ok"])
            self.assertIsNone(payload["failure_code"])
            self.assertEqual(payload["codex_exit_code"], 0)
            self.assertEqual(payload["container_exit_code"], 0)
            self.assertTrue(payload["artifact_validation"]["exists"])
            self.assertTrue(payload["artifact_validation"]["parsed"])

    def test_runtime_contract_file_matches_request_shape(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            repo_path = root / "repo"
            init_repo(repo_path)

            request = RealCodexWorkerRequest(
                repo_path=repo_path,
                base_branch="main",
                docker_image="agent-swarm-codex-runtime:local",
                output_root=root / "runs",
                prompt="OK",
            )
            result = RealCodexWorkerValidationRunner(runtime=SimulatedRuntime()).run(request)
            contract_payload = json.loads(
                (result.validation_report_path.parent / "worker-runtime-contract.json").read_text(encoding="utf-8")
            )

            self.assertEqual(contract_payload["worker_id"], "W01")
            self.assertEqual(contract_payload["task_id"], "hello_validation")
            self.assertEqual(contract_payload["workspace_path"], "/workspace")
            self.assertEqual(contract_payload["worktree_path"], "/desktop/.agent-worktrees/demo-worker")
            self.assertEqual(contract_payload["prompt_file"], "prompt.txt")
            self.assertEqual(contract_payload["expected_artifact"], "agent_result.yaml")

    def test_lifecycle_records_agent_started_before_agent_exited(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            repo_path = root / "repo"
            init_repo(repo_path)

            request = RealCodexWorkerRequest(
                repo_path=repo_path,
                base_branch="main",
                docker_image="agent-swarm-codex-runtime:local",
                output_root=root / "runs",
                prompt="OK",
            )
            result = RealCodexWorkerValidationRunner(runtime=SimulatedRuntime()).run(request)
            events = read_lifecycle_events(result.validation_report_path.parent / "worker-lifecycle.jsonl")

            self.assertLess(events.index("agent_started"), events.index("agent_exited"))

    def test_failure_result_preserves_explicit_failure_code(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            repo_path = root / "repo"
            init_repo(repo_path)

            request = RealCodexWorkerRequest(
                repo_path=repo_path,
                base_branch="main",
                docker_image="agent-swarm-codex-runtime:local",
                output_root=root / "runs",
                prompt="OK",
            )
            result = RealCodexWorkerValidationRunner(runtime=SimulatedRuntime(scenario="codex_failure")).run(request)

            self.assertFalse(result.ok)
            self.assertEqual(result.failure_code, RuntimeFailureCode.CODEX_EXEC_FAILURE)


if __name__ == "__main__":
    unittest.main()
