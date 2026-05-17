from __future__ import annotations

import subprocess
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
    def __init__(self, *, launch_log: list[str]) -> None:
        super().__init__()
        self._launch_log = launch_log

    def launch(self, launch):
        self._launch_log.append(launch.request.worker_id)
        return super().launch(launch)


class ReplayHardeningTests(unittest.TestCase):
    def assert_layered_launch_order(self, launch_log: list[str]) -> None:
        self.assertEqual(launch_log[0], "W01")
        self.assertEqual(set(launch_log[1:3]), {"W02", "W03"})
        self.assertEqual(launch_log[3], "W04")

    def test_replay_invalidates_trusted_workers_when_frozen_base_ref_changes(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            repo_path = root / "repo"
            init_repo(repo_path)
            workers = build_dependency_workers()

            source = MultiWorkerSupervisorRunner(
                worker_runner_factory=lambda _spec: RealCodexWorkerValidationRunner(runtime=DependencyArtifactRuntime())
            ).run(
                MultiWorkerSupervisorRequest(
                    repo_path=repo_path,
                    base_branch="main",
                    docker_image="agent-swarm-codex-runtime:local",
                    output_root=root / "source-runs",
                    final_gate_path=root / "reports" / "runtime" / "source_final_gate.yaml",
                    run_id="source_run",
                    workers=workers,
                )
            )
            self.assertTrue(source.passed)

            readme = repo_path / "README.md"
            readme.write_text(readme.read_text(encoding="utf-8") + "advance\n", encoding="utf-8")
            subprocess.run(["git", "-C", repo_path, "add", "README.md"], check=True)
            subprocess.run(
                ["git", "-C", repo_path, "commit", "-m", "advance base after source run"],
                check=True,
                capture_output=True,
                text=True,
            )

            launch_log: list[str] = []
            replay = MultiWorkerSupervisorRunner(
                worker_runner_factory=lambda _spec: RealCodexWorkerValidationRunner(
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
                    replay_from_run_id="source_run",
                    workers=workers,
                )
            )

            self.assertTrue(replay.passed)
            self.assert_layered_launch_order(launch_log)

            replay_trace = parse_yaml_mapping(replay.replay_execution_trace_path.read_text(encoding="utf-8"))
            self.assertEqual(replay_trace["reused_workers"], [])
            self.assertEqual(replay_trace["rerun_workers"], ["W01", "W02", "W03", "W04"])

            recovery_decision = parse_yaml_mapping(replay.recovery_decision_path.read_text(encoding="utf-8"))
            self.assertEqual(recovery_decision["source_frozen_base_ref"], source.frozen_base_ref)
            self.assertNotEqual(recovery_decision["current_frozen_base_ref"], source.frozen_base_ref)
            self.assertEqual(
                recovery_decision["workers"]["W01"]["reason"],
                "trusted source worker invalidated because the frozen base ref changed",
            )

    def test_missing_validation_report_forces_worker_rerun(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            repo_path = root / "repo"
            init_repo(repo_path)
            workers = build_dependency_workers()

            source = MultiWorkerSupervisorRunner(
                worker_runner_factory=lambda _spec: RealCodexWorkerValidationRunner(runtime=DependencyArtifactRuntime())
            ).run(
                MultiWorkerSupervisorRequest(
                    repo_path=repo_path,
                    base_branch="main",
                    docker_image="agent-swarm-codex-runtime:local",
                    output_root=root / "source-runs",
                    final_gate_path=root / "reports" / "runtime" / "source_final_gate.yaml",
                    run_id="source_run",
                    workers=workers,
                )
            )
            self.assertTrue(source.passed)

            worker_state = parse_yaml_mapping(source.worker_state_path.read_text(encoding="utf-8"))
            validation_report = Path(worker_state["workers"]["W01"]["validation_report_path"])
            validation_report.unlink()

            launch_log: list[str] = []
            replay = MultiWorkerSupervisorRunner(
                worker_runner_factory=lambda _spec: RealCodexWorkerValidationRunner(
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
                    replay_from_run_id="source_run",
                    workers=workers,
                )
            )

            self.assertTrue(replay.passed)
            self.assert_layered_launch_order(launch_log)
            decision = parse_yaml_mapping(replay.recovery_decision_path.read_text(encoding="utf-8"))
            self.assertEqual(
                decision["workers"]["W01"]["reason"],
                "trusted source worker invalidated because its validation report is missing",
            )


if __name__ == "__main__":
    unittest.main()
