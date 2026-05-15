from __future__ import annotations

import tempfile
from pathlib import Path
import unittest

from swarm_orchestrator.runtime import (
    ArtifactDependency,
    DependencyDagValidationError,
    DependencyDagValidator,
    MultiWorkerSupervisorRequest,
    MultiWorkerSupervisorRunner,
    SupervisorWorkerSpec,
)

from tests.runtime_test_support import init_repo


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


class DependencyDagValidationTests(unittest.TestCase):
    def test_valid_dag_passes(self) -> None:
        dag = DependencyDagValidator().validate(build_dependency_workers())

        self.assertEqual(dag.topological_order, ("W01", "W02", "W03", "W04"))
        self.assertEqual(dag.execution_layers, (("W01",), ("W02", "W03"), ("W04",)))

    def test_cycle_rejected(self) -> None:
        workers = build_dependency_workers()
        workers[0].depends_on = ("W04",)

        with self.assertRaises(DependencyDagValidationError) as context:
            DependencyDagValidator().validate(workers)

        self.assertEqual(context.exception.code, "DAG_CYCLE_DETECTED")

    def test_duplicate_worker_ids_rejected(self) -> None:
        workers = build_dependency_workers()
        workers[3].worker_id = "W03"

        with self.assertRaises(DependencyDagValidationError) as context:
            DependencyDagValidator().validate(workers)

        self.assertEqual(context.exception.code, "INVALID_DAG_SCHEMA")

    def test_unknown_dependency_rejected(self) -> None:
        workers = build_dependency_workers()
        workers[1].depends_on = ("W99",)

        with self.assertRaises(DependencyDagValidationError) as context:
            DependencyDagValidator().validate(workers)

        self.assertEqual(context.exception.code, "INVALID_DAG_SCHEMA")

    def test_invalid_artifact_reference_rejected(self) -> None:
        workers = build_dependency_workers()
        workers[1].consumes = (ArtifactDependency(worker_id="W01", artifact="missing.yaml"),)

        with self.assertRaises(DependencyDagValidationError) as context:
            DependencyDagValidator().validate(workers)

        self.assertEqual(context.exception.code, "INVALID_DAG_SCHEMA")

    def test_topological_order_is_deterministic(self) -> None:
        validator = DependencyDagValidator()

        first = validator.validate(build_dependency_workers())
        second = validator.validate(build_dependency_workers())

        self.assertEqual(first.topological_order, second.topological_order)
        self.assertEqual(first.execution_layers, second.execution_layers)

    def test_invalid_dag_fails_before_runtime_launch(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            repo_path = root / "repo"
            init_repo(repo_path)
            workers = build_dependency_workers()
            workers[1].depends_on = ("W99",)

            class ShouldNotRun:
                def run(self, _request):
                    raise AssertionError("runtime should not launch for an invalid DAG")

            runner = MultiWorkerSupervisorRunner(worker_runner_factory=lambda _spec: ShouldNotRun())

            with self.assertRaises(DependencyDagValidationError):
                runner.run(
                    MultiWorkerSupervisorRequest(
                        repo_path=repo_path,
                        base_branch="main",
                        docker_image="agent-swarm-codex-runtime:local",
                        output_root=root / "runs",
                        final_gate_path=root / "reports" / "runtime" / "final_gate.yaml",
                        run_id="dependency_dag_validation",
                        workers=workers,
                    )
                )


if __name__ == "__main__":
    unittest.main()
