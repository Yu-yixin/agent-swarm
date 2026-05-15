from __future__ import annotations

import tempfile
from pathlib import Path
import unittest

from swarm_orchestrator.runtime import (
    RealCodexWorkerRequest,
    RealCodexWorkerValidationRunner,
    RuntimeFailureCode,
    WorkerSupplementalArtifactWriter,
    parse_yaml_mapping,
)

from tests.runtime_test_support import SimulatedRuntime, init_repo


class MissingMetricsArtifactWriter(WorkerSupplementalArtifactWriter):
    def write(self, *, request, result, metrics) -> None:
        super().write(request=request, result=result, metrics=metrics)
        if result.metrics_artifact_path.exists():
            result.metrics_artifact_path.unlink()


class InvalidMetricsArtifactWriter(WorkerSupplementalArtifactWriter):
    def write(self, *, request, result, metrics) -> None:
        super().write(request=request, result=result, metrics=metrics)
        result.metrics_artifact_path.write_text("duration_ms:\n  total: nope\n", encoding="utf-8")


class WorkerMetricsArtifactTests(unittest.TestCase):
    def test_worker_runner_generates_metrics_artifact(self) -> None:
        result = self._run()

        payload = parse_yaml_mapping(result.metrics_artifact_path.read_text(encoding="utf-8"))
        self.assertEqual(payload["schema_version"], "v1")
        self.assertEqual(payload["worker_id"], "W01")
        self.assertEqual(payload["task_id"], "hello_validation")
        self.assertGreaterEqual(payload["duration_ms"]["total"], 0)
        self.assertIn("agent_result", payload["artifact_bytes"])
        self.assertIn("verification", payload["artifact_bytes"])
        self.assertIn("metrics", payload["artifact_bytes"])

    def test_missing_metrics_artifact_fails_deterministically(self) -> None:
        result = self._run(writer=MissingMetricsArtifactWriter())

        self.assertFalse(result.ok)
        self.assertEqual(result.failure_code, RuntimeFailureCode.METRICS_ARTIFACT_MISSING)

    def test_invalid_metrics_artifact_fails_deterministically(self) -> None:
        result = self._run(writer=InvalidMetricsArtifactWriter())

        self.assertFalse(result.ok)
        self.assertEqual(result.failure_code, RuntimeFailureCode.METRICS_ARTIFACT_INVALID)

    def _run(self, writer: WorkerSupplementalArtifactWriter | None = None):
        temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(temp_dir.cleanup)
        root = Path(temp_dir.name)
        repo_path = root / "repo"
        init_repo(repo_path)
        return RealCodexWorkerValidationRunner(
            runtime=SimulatedRuntime(),
            artifact_writer=writer,
        ).run(
            RealCodexWorkerRequest(
                repo_path=repo_path,
                base_branch="main",
                docker_image="agent-swarm-codex-runtime:local",
                output_root=root / "runs",
                prompt="OK",
            )
        )


if __name__ == "__main__":
    unittest.main()
