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


class RecoveryStatePersistenceTests(unittest.TestCase):
    def test_failed_run_persists_trustworthy_worker_and_artifact_state(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            repo_path = root / "repo"
            init_repo(repo_path)

            def factory(spec: SupervisorWorkerSpec) -> RealCodexWorkerValidationRunner:
                scenario = "dirty_worktree" if spec.worker_id == "W02" else "success"
                return RealCodexWorkerValidationRunner(runtime=DependencyArtifactRuntime(scenario=scenario))

            result = MultiWorkerSupervisorRunner(worker_runner_factory=factory).run(
                MultiWorkerSupervisorRequest(
                    repo_path=repo_path,
                    base_branch="main",
                    docker_image="agent-swarm-codex-runtime:local",
                    output_root=root / "runs",
                    final_gate_path=root / "reports" / "runtime" / "final_gate.yaml",
                    run_id="failure_state_validation",
                    workers=build_dependency_workers(),
                )
            )

            self.assertFalse(result.passed)
            run_state = parse_yaml_mapping(result.run_state_path.read_text(encoding="utf-8"))
            worker_state = parse_yaml_mapping(result.worker_state_path.read_text(encoding="utf-8"))
            artifact_lineage = parse_yaml_mapping(result.artifact_lineage_path.read_text(encoding="utf-8"))

            self.assertEqual(run_state["status"], "FAILED")
            self.assertEqual(worker_state["workers"]["W01"]["state"], "SUCCESS_TRUSTED")
            self.assertEqual(worker_state["workers"]["W02"]["state"], "FAILED_UNTRUSTED")
            self.assertEqual(worker_state["workers"]["W03"]["state"], "SUCCESS_TRUSTED")
            self.assertEqual(worker_state["workers"]["W04"]["state"], "BLOCKED_UPSTREAM")

            artifacts = {item["artifact_id"]: item for item in artifact_lineage["artifacts"]}
            self.assertEqual(artifacts["W01:agent_result.yaml"]["trust_state"], "TRUSTED")
            self.assertEqual(artifacts["W02:agent_result.yaml"]["trust_state"], "UNTRUSTED")
            self.assertEqual(artifacts["W02:analysis_a.yaml"]["trust_state"], "UNTRUSTED")
            self.assertNotIn("W04:final_summary.yaml", artifacts)


if __name__ == "__main__":
    unittest.main()
