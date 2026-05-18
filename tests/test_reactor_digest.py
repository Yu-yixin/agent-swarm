from __future__ import annotations

import tempfile
from pathlib import Path
import unittest

from swarm_orchestrator.reactor import ReactorDigestGenerator
from swarm_orchestrator.runtime import (
    MultiWorkerSupervisorRequest,
    MultiWorkerSupervisorRunner,
    RealCodexWorkerRequest,
    RealCodexWorkerValidationRunner,
    WorkerSupplementalArtifactWriter,
    parse_yaml_mapping,
)

from tests.runtime_test_support import SimulatedRuntime, init_repo
from tests.test_multi_worker_supervisor import build_worker_specs


class MissingVerificationArtifactWriter(WorkerSupplementalArtifactWriter):
    def write(self, *, request, result, metrics) -> None:
        super().write(request=request, result=result, metrics=metrics)
        if request.worker_id == "W02" and result.verification_artifact_path.exists():
            result.verification_artifact_path.unlink()


class InvalidMetricsArtifactWriter(WorkerSupplementalArtifactWriter):
    def write(self, *, request, result, metrics) -> None:
        super().write(request=request, result=result, metrics=metrics)
        if request.worker_id == "W02":
            result.metrics_artifact_path.write_text("duration_ms:\n  total: nope\n", encoding="utf-8")


class ReactorDigestTests(unittest.TestCase):
    def test_all_workers_success_digest_counts_are_correct(self) -> None:
        digest = self._run_and_read_digest()

        self.assertEqual(digest["workers"]["total"], 3)
        self.assertEqual(digest["workers"]["success"], 3)
        self.assertEqual(digest["workers"]["failed"], 0)
        self.assertTrue(digest["validation"]["all_artifacts_present"])
        self.assertTrue(digest["validation"]["all_artifacts_schema_valid"])

    def test_missing_verification_records_failure(self) -> None:
        digest = self._run_and_read_digest(writer=MissingVerificationArtifactWriter())

        self.assertEqual(digest["workers"]["success"], 2)
        self.assertEqual(digest["workers"]["failed"], 1)
        self.assertEqual(digest["failures"][0]["worker_id"], "W02")
        self.assertEqual(digest["failures"][0]["code"], "VERIFICATION_ARTIFACT_MISSING")

    def test_invalid_metrics_records_failure(self) -> None:
        digest = self._run_and_read_digest(writer=InvalidMetricsArtifactWriter())

        self.assertEqual(digest["workers"]["success"], 2)
        self.assertEqual(digest["workers"]["failed"], 1)
        self.assertEqual(digest["failures"][0]["worker_id"], "W02")
        self.assertEqual(digest["failures"][0]["code"], "METRICS_ARTIFACT_INVALID")

    def test_reactor_does_not_mutate_worker_artifacts(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            repo_path = root / "repo"
            init_repo(repo_path)
            request = MultiWorkerSupervisorRequest(
                repo_path=repo_path,
                base_branch="main",
                docker_image="agent-swarm-codex-runtime:local",
                output_root=root / "runs",
                final_gate_path=root / "reports" / "runtime" / "final_gate.yaml",
                run_id="reactor_digest_validation",
                workers=build_worker_specs(),
            )
            runner = MultiWorkerSupervisorRunner(
                worker_runner_factory=lambda _spec: RealCodexWorkerValidationRunner(runtime=SimulatedRuntime())
            )
            result = runner.run(request)
            worker_artifact = result.artifact_root / "workers" / "W01" / "verification.yaml"
            before = worker_artifact.read_text(encoding="utf-8")

            ReactorDigestGenerator().generate(run_id=request.run_id, artifact_root=result.artifact_root)

            after = worker_artifact.read_text(encoding="utf-8")
            self.assertEqual(before, after)

    def test_digest_schema_is_deterministic(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            repo_path = root / "repo"
            init_repo(repo_path)
            request = MultiWorkerSupervisorRequest(
                repo_path=repo_path,
                base_branch="main",
                docker_image="agent-swarm-codex-runtime:local",
                output_root=root / "runs",
                final_gate_path=root / "reports" / "runtime" / "final_gate.yaml",
                run_id="reactor_digest_validation",
                workers=build_worker_specs(),
            )
            runner = MultiWorkerSupervisorRunner(
                worker_runner_factory=lambda _spec: RealCodexWorkerValidationRunner(runtime=SimulatedRuntime())
            )
            result = runner.run(request)
            first = result.reactor_digest_path.read_text(encoding="utf-8")

            ReactorDigestGenerator().generate(run_id=request.run_id, artifact_root=result.artifact_root)

            second = result.reactor_digest_path.read_text(encoding="utf-8")
            self.assertEqual(first, second)

    def _run_and_read_digest(self, writer: WorkerSupplementalArtifactWriter | None = None):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            repo_path = root / "repo"
            init_repo(repo_path)

            def factory(spec) -> RealCodexWorkerValidationRunner:
                return RealCodexWorkerValidationRunner(
                    runtime=SimulatedRuntime(),
                    artifact_writer=writer,
                )

            result = MultiWorkerSupervisorRunner(worker_runner_factory=factory).run(
                MultiWorkerSupervisorRequest(
                    repo_path=repo_path,
                    base_branch="main",
                    docker_image="agent-swarm-codex-runtime:local",
                    output_root=root / "runs",
                    final_gate_path=root / "reports" / "runtime" / "final_gate.yaml",
                    run_id="reactor_digest_validation",
                    workers=build_worker_specs(),
                    parallel_execution=False,
                )
            )
            return parse_yaml_mapping(result.reactor_digest_path.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
