from __future__ import annotations

import tempfile
from pathlib import Path
import unittest

from swarm_orchestrator.runtime import (
    ArtifactDependency,
    MultiWorkerSupervisorRequest,
    MultiWorkerSupervisorRunner,
    RealCodexWorkerValidationRunner,
    SupervisorWorkerSpec,
    parse_yaml_mapping,
)

from tests.runtime_test_support import DependencyArtifactRuntime, init_repo


def build_dependency_workers() -> list[SupervisorWorkerSpec]:
    prompt = "Reply with exactly OK and nothing else."
    return [
        SupervisorWorkerSpec(
            worker_id="W01",
            task_id="produce_base",
            branch="worker/W01-produce-base",
            prompt=prompt,
            produces=("base_summary.yaml",),
        ),
        SupervisorWorkerSpec(
            worker_id="W02",
            task_id="consume_base_a",
            branch="worker/W02-consume-base-a",
            prompt=prompt,
            depends_on=("W01",),
            consumes=(ArtifactDependency(worker_id="W01", artifact="base_summary.yaml"),),
            produces=("analysis_a.yaml",),
        ),
        SupervisorWorkerSpec(
            worker_id="W03",
            task_id="consume_base_b",
            branch="worker/W03-consume-base-b",
            prompt=prompt,
            depends_on=("W01",),
            consumes=(ArtifactDependency(worker_id="W01", artifact="base_summary.yaml"),),
            produces=("analysis_b.yaml",),
        ),
        SupervisorWorkerSpec(
            worker_id="W04",
            task_id="aggregate_results",
            branch="worker/W04-aggregate-results",
            prompt=prompt,
            depends_on=("W02", "W03"),
            consumes=(
                ArtifactDependency(worker_id="W02", artifact="analysis_a.yaml"),
                ArtifactDependency(worker_id="W03", artifact="analysis_b.yaml"),
            ),
            produces=("final_summary.yaml",),
        ),
    ]


class InvalidDigestReactor:
    def generate(self, *, run_id: str, artifact_root: Path) -> Path:
        path = artifact_root / "reactor" / "supervisor_digest.yaml"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("dag:\n  total_workers: nope\n", encoding="utf-8")
        return path


class MissingDigestReactor:
    def generate(self, *, run_id: str, artifact_root: Path) -> Path:
        return artifact_root / "reactor" / "supervisor_digest.yaml"


class FinalGateDagValidationTests(unittest.TestCase):
    def test_completed_dag_passes(self) -> None:
        gate = self._run_and_read_gate({})

        self.assertTrue(gate["passed"])
        self.assertTrue(gate["dag"]["passed"])
        self.assertEqual(gate["dag"]["total_workers"], 4)
        self.assertEqual(gate["dag"]["completed_workers"], 4)
        self.assertEqual(gate["dag"]["blocked_workers"], 0)
        self.assertEqual(gate["dag"]["failed_workers"], 0)

    def test_blocked_dag_fails(self) -> None:
        gate = self._run_and_read_gate({"W02": "codex_failure"})

        self.assertFalse(gate["passed"])
        codes = [failure["code"] for failure in gate["blocking_failures"]]
        self.assertIn("DAG_BLOCKED_WORKERS_PRESENT", codes)
        self.assertIn("DAG_EXECUTION_INCOMPLETE", codes)

    def test_failed_dag_fails(self) -> None:
        gate = self._run_and_read_gate({"W04": "codex_failure"})

        self.assertFalse(gate["passed"])
        codes = [failure["code"] for failure in gate["blocking_failures"]]
        self.assertIn("DAG_FAILED_WORKERS_PRESENT", codes)

    def test_missing_dag_digest_fails(self) -> None:
        gate = self._run_and_read_gate({}, reactor=MissingDigestReactor())

        self.assertFalse(gate["passed"])
        self.assertEqual(gate["blocking_failures"][0]["code"], "REACTOR_DIGEST_MISSING")

    def test_invalid_dag_digest_fails(self) -> None:
        gate = self._run_and_read_gate({}, reactor=InvalidDigestReactor())

        self.assertFalse(gate["passed"])
        self.assertEqual(gate["blocking_failures"][0]["code"], "REACTOR_DIGEST_INVALID")

    def _run_and_read_gate(self, scenarios: dict[str, str], reactor=None):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            repo_path = root / "repo"
            init_repo(repo_path)

            def factory(spec: SupervisorWorkerSpec) -> RealCodexWorkerValidationRunner:
                return RealCodexWorkerValidationRunner(
                    runtime=DependencyArtifactRuntime(scenario=scenarios.get(spec.worker_id, "success"))
                )

            runner = MultiWorkerSupervisorRunner(
                worker_runner_factory=factory,
                reactor_digest_generator=reactor,
            )
            result = runner.run(
                MultiWorkerSupervisorRequest(
                    repo_path=repo_path,
                    base_branch="main",
                    docker_image="agent-swarm-codex-runtime:local",
                    output_root=root / "runs",
                    final_gate_path=root / "reports" / "runtime" / "final_gate.yaml",
                    run_id="dependency_dag_validation",
                    workers=build_dependency_workers(),
                )
            )
            return parse_yaml_mapping(result.final_gate_path.read_text(encoding="utf-8"))
