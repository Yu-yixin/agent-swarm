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


class RecordingDependencyRuntime(DependencyArtifactRuntime):
    def __init__(self, *, launch_log: list[str], scenario: str = "success") -> None:
        super().__init__(scenario=scenario)
        self._launch_log = launch_log

    def launch(self, launch):
        self._launch_log.append(launch.request.worker_id)
        return super().launch(launch)


class FailureRecoveryReplayTests(unittest.TestCase):
    def test_partial_replay_reuses_only_trusted_workers(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            repo_path = root / "repo"
            init_repo(repo_path)
            workers = build_dependency_workers()

            failed = MultiWorkerSupervisorRunner(
                worker_runner_factory=lambda spec: RealCodexWorkerValidationRunner(
                    runtime=DependencyArtifactRuntime(
                        scenario="dirty_worktree" if spec.worker_id == "W02" else "success"
                    )
                )
            ).run(
                MultiWorkerSupervisorRequest(
                    repo_path=repo_path,
                    base_branch="main",
                    docker_image="agent-swarm-codex-runtime:local",
                    output_root=root / "failed-runs",
                    final_gate_path=root / "reports" / "runtime" / "failed_final_gate.yaml",
                    run_id="failed_source_run",
                    workers=workers,
                )
            )

            self.assertFalse(failed.passed)
            source_decision = parse_yaml_mapping(failed.recovery_decision_path.read_text(encoding="utf-8"))
            self.assertEqual(source_decision["summary"]["reusable_workers"], ["W01", "W03"])

            prior_artifact = (failed.artifact_root / "workers" / "W01" / "agent_result.yaml").read_text(encoding="utf-8")
            launch_log: list[str] = []
            replay = MultiWorkerSupervisorRunner(
                worker_runner_factory=lambda spec: RealCodexWorkerValidationRunner(
                    runtime=RecordingDependencyRuntime(launch_log=launch_log)
                )
            ).run(
                MultiWorkerSupervisorRequest(
                    repo_path=repo_path,
                    base_branch="main",
                    docker_image="agent-swarm-codex-runtime:local",
                    output_root=root / "replay-runs",
                    final_gate_path=root / "reports" / "runtime" / "replay_final_gate.yaml",
                    run_id="replay_run",
                    replay_from_run_id="failed_source_run",
                    workers=workers,
                )
            )

            self.assertTrue(replay.passed)
            self.assertEqual(launch_log, ["W02", "W04"])

            replay_trace = parse_yaml_mapping(replay.replay_execution_trace_path.read_text(encoding="utf-8"))
            self.assertEqual(replay_trace["reused_workers"], ["W01", "W03"])
            self.assertEqual(replay_trace["rerun_workers"], ["W02", "W04"])

            final_gate = parse_yaml_mapping(replay.final_gate_path.read_text(encoding="utf-8"))
            self.assertEqual(final_gate["recovery"]["source_run_id"], "failed_source_run")
            self.assertEqual(final_gate["recovery"]["reusable_workers"], ["W01", "W03"])
            self.assertEqual(prior_artifact, (failed.artifact_root / "workers" / "W01" / "agent_result.yaml").read_text(encoding="utf-8"))
            self.assertTrue(replay.cleanup.git_status_clean)
            self.assertFalse(replay.cleanup.orphan_worktrees)
            self.assertFalse(replay.cleanup.temp_prompt_files)


if __name__ == "__main__":
    unittest.main()
