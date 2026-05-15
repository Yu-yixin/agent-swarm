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


class ReactorDagDigestTests(unittest.TestCase):
    def test_successful_dag_summarized_correctly(self) -> None:
        digest = self._run_and_read_digest({})

        self.assertEqual(digest["dag"]["total_workers"], 4)
        self.assertEqual(digest["dag"]["completed"], ["W01", "W02", "W03", "W04"])
        self.assertEqual(digest["dag"]["blocked"], [])
        self.assertEqual(digest["dag"]["failed"], [])
        self.assertEqual(digest["dag"]["execution_layers"], [["W01"], ["W02", "W03"], ["W04"]])

    def test_blocked_downstream_summarized_correctly(self) -> None:
        digest = self._run_and_read_digest({"W02": "codex_failure"})

        self.assertEqual(digest["dag"]["failed"][0]["worker_id"], "W02")
        self.assertEqual(digest["dag"]["failed"][0]["reason"], "CODEX_EXEC_FAILURE")
        self.assertEqual(digest["dag"]["blocked"][0]["worker_id"], "W04")
        self.assertEqual(digest["dag"]["blocked"][0]["reason"], "UPSTREAM_WORKER_FAILED")

    def test_execution_layers_deterministic(self) -> None:
        first = self._run_and_read_digest({})
        second = self._run_and_read_digest({})

        self.assertEqual(first["dag"]["execution_layers"], second["dag"]["execution_layers"])

    def test_dag_metrics_deterministic(self) -> None:
        digest = self._run_and_read_digest({})

        self.assertEqual(digest["dag_metrics"]["max_parallelism"], 2)
        self.assertEqual(digest["dag_metrics"]["critical_path_length"], 3)
        self.assertEqual(digest["dag_metrics"]["blocked_worker_count"], 0)

    def _run_and_read_digest(self, scenarios: dict[str, str]):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            repo_path = root / "repo"
            init_repo(repo_path)

            def factory(spec: SupervisorWorkerSpec) -> RealCodexWorkerValidationRunner:
                return RealCodexWorkerValidationRunner(
                    runtime=DependencyArtifactRuntime(scenario=scenarios.get(spec.worker_id, "success"))
                )

            result = MultiWorkerSupervisorRunner(worker_runner_factory=factory).run(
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
            return parse_yaml_mapping(result.reactor_digest_path.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
