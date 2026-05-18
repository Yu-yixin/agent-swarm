from __future__ import annotations

import tempfile
from pathlib import Path
import unittest

from swarm_orchestrator.runtime import (
    MultiWorkerSupervisorRequest,
    MultiWorkerSupervisorRunner,
    RealCodexWorkerValidationRunner,
    SupervisorDigestGateGenerator,
    WorkerSupplementalArtifactWriter,
    parse_yaml_mapping,
)

from tests.runtime_test_support import SimulatedRuntime, init_repo
from tests.test_multi_worker_supervisor import build_worker_specs


class InvalidDigestReactor:
    def generate(self, *, run_id: str, artifact_root: Path) -> Path:
        path = artifact_root / "reactor" / "supervisor_digest.yaml"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("workers:\n  total: nope\n", encoding="utf-8")
        return path


class MissingDigestReactor:
    def generate(self, *, run_id: str, artifact_root: Path) -> Path:
        return artifact_root / "reactor" / "supervisor_digest.yaml"


class SupervisorDigestOnlyGateTests(unittest.TestCase):
    def test_final_gate_is_generated_from_reactor_digest(self) -> None:
        gate = self._run_and_read_gate()

        self.assertTrue(gate["passed"])
        self.assertEqual(gate["source"]["type"], "reactor_digest")
        self.assertEqual(gate["worker_count"], 3)
        self.assertEqual(gate["success_count"], 3)
        self.assertEqual(gate["failure_count"], 0)
        self.assertEqual(gate["blocking_failures"], [])

    def test_missing_reactor_digest_reports_blocking_failure(self) -> None:
        gate = self._run_and_read_gate(reactor=MissingDigestReactor())

        self.assertFalse(gate["passed"])
        self.assertEqual(gate["blocking_failures"][0]["code"], "REACTOR_DIGEST_MISSING")

    def test_invalid_reactor_digest_reports_blocking_failure(self) -> None:
        gate = self._run_and_read_gate(reactor=InvalidDigestReactor())

        self.assertFalse(gate["passed"])
        self.assertEqual(gate["blocking_failures"][0]["code"], "REACTOR_DIGEST_INVALID")

    def test_gate_path_does_not_read_raw_worker_artifacts(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            repo_path = root / "repo"
            init_repo(repo_path)
            artifact_root = repo_path / ".artifacts" / "digest_only_validation"
            final_gate_path = artifact_root / "supervisor" / "final_gate.yaml"
            runner = MultiWorkerSupervisorRunner(
                worker_runner_factory=lambda _spec: RealCodexWorkerValidationRunner(runtime=SimulatedRuntime())
            )
            result = runner.run(
                MultiWorkerSupervisorRequest(
                    repo_path=repo_path,
                    base_branch="main",
                    docker_image="agent-swarm-codex-runtime:local",
                    output_root=root / "runs",
                    final_gate_path=final_gate_path,
                    run_id="digest_only_validation",
                    workers=build_worker_specs(),
                    parallel_execution=False,
                )
            )
            workers_root = artifact_root / "workers"
            for path in workers_root.rglob("*"):
                if path.is_file():
                    path.unlink()

            gate = SupervisorDigestGateGenerator().generate(
                run_id="digest_only_validation",
                repo_path=repo_path,
                artifact_root=artifact_root,
                final_gate_path=result.final_gate_path,
                cleanup=result.cleanup,
            )

            self.assertTrue(gate["passed"])
            self.assertEqual(gate["source"]["type"], "reactor_digest")

    def _run_and_read_gate(self, reactor=None):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            repo_path = root / "repo"
            init_repo(repo_path)
            artifact_root = repo_path / ".artifacts" / "digest_only_validation"
            final_gate_path = artifact_root / "supervisor" / "final_gate.yaml"
            runner = MultiWorkerSupervisorRunner(
                worker_runner_factory=lambda _spec: RealCodexWorkerValidationRunner(runtime=SimulatedRuntime()),
                reactor_digest_generator=reactor,
            )
            result = runner.run(
                MultiWorkerSupervisorRequest(
                    repo_path=repo_path,
                    base_branch="main",
                    docker_image="agent-swarm-codex-runtime:local",
                    output_root=root / "runs",
                    final_gate_path=final_gate_path,
                    run_id="digest_only_validation",
                    workers=build_worker_specs(),
                    parallel_execution=False,
                )
            )
            return parse_yaml_mapping(result.final_gate_path.read_text(encoding="utf-8"))
