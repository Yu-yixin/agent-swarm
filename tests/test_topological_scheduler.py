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


class RecordingRuntime(DependencyArtifactRuntime):
    def __init__(self, *, launch_log: list[str], scenario: str = "success") -> None:
        super().__init__(scenario=scenario)
        self._launch_log = launch_log

    def launch(self, launch):
        self._launch_log.append(launch.request.worker_id)
        return super().launch(launch)


class TopologicalSchedulerTests(unittest.TestCase):
    def assert_layered_launch_order(self, launch_log: list[str]) -> None:
        self.assertEqual(launch_log[0], "W01")
        self.assertEqual(set(launch_log[1:3]), {"W02", "W03"})
        self.assertEqual(launch_log[3], "W04")

    def test_downstream_waits_for_upstream(self) -> None:
        result, launch_log = self._run_with_scenarios({})
        trace = parse_yaml_mapping(result.dag_execution_trace_path.read_text(encoding="utf-8"))

        self.assert_layered_launch_order(launch_log)
        self.assertEqual(trace["execution_order"], ["W01", "W02", "W03", "W04"])
        self.assertEqual(trace["execution_layers"], [["W01"], ["W02", "W03"], ["W04"]])

    def test_independent_nodes_run_after_dependencies_satisfied(self) -> None:
        result, _launch_log = self._run_with_scenarios({})
        trace = parse_yaml_mapping(result.dag_execution_trace_path.read_text(encoding="utf-8"))

        self.assertEqual(trace["worker_states"]["W01"]["state"], "success")
        self.assertEqual(trace["worker_states"]["W02"]["layer"], 1)
        self.assertEqual(trace["worker_states"]["W03"]["layer"], 1)
        self.assertEqual(trace["worker_states"]["W04"]["layer"], 2)

    def test_upstream_failure_blocks_downstream(self) -> None:
        result, launch_log = self._run_with_scenarios({"W02": "codex_failure"})
        trace = parse_yaml_mapping(result.dag_execution_trace_path.read_text(encoding="utf-8"))

        self.assertEqual(launch_log[0], "W01")
        self.assertEqual(set(launch_log[1:3]), {"W02", "W03"})
        self.assertEqual(result.workers["W04"].status, "blocked")
        self.assertEqual(result.workers["W04"].failure_code, "UPSTREAM_WORKER_FAILED")
        self.assertEqual(trace["worker_states"]["W04"]["state"], "blocked")
        self.assertEqual(trace["worker_states"]["W04"]["reason"], "UPSTREAM_WORKER_FAILED")

    def test_scheduler_trace_is_deterministic(self) -> None:
        first, _ = self._run_with_scenarios({})
        second, _ = self._run_with_scenarios({})

        self.assertEqual(
            first.dag_execution_trace_path.read_text(encoding="utf-8"),
            second.dag_execution_trace_path.read_text(encoding="utf-8"),
        )

    def test_no_worker_starts_before_dependencies_ready(self) -> None:
        _result, launch_log = self._run_with_scenarios({"W01": "codex_failure"})

        self.assertEqual(launch_log, ["W01"])

    def _run_with_scenarios(self, scenarios: dict[str, str]):
        launch_log: list[str] = []
        temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(temp_dir.cleanup)
        root = Path(temp_dir.name)
        repo_path = root / "repo"
        init_repo(repo_path)

        def factory(spec: SupervisorWorkerSpec) -> RealCodexWorkerValidationRunner:
            return RealCodexWorkerValidationRunner(
                runtime=RecordingRuntime(
                    launch_log=launch_log,
                    scenario=scenarios.get(spec.worker_id, "success"),
                )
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
        return result, launch_log


if __name__ == "__main__":
    unittest.main()
