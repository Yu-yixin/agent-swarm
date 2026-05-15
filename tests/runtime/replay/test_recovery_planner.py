from __future__ import annotations

import tempfile
from pathlib import Path
import unittest

from swarm_orchestrator.runtime import (
    ArtifactDependency,
    MultiWorkerSupervisorRequest,
    MultiWorkerSupervisorRunner,
    RecoveryPlanner,
    RealCodexWorkerRequest,
    RealCodexWorkerRunResult,
    SupervisorWorkerSpec,
    parse_yaml_mapping,
)
from swarm_orchestrator.runtime.dependency_dag import DependencyDagValidator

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


class CrashRunner:
    def run(self, request: RealCodexWorkerRequest) -> RealCodexWorkerRunResult:
        raise RuntimeError(f"crash during {request.worker_id}")


class RecoveryPlannerTests(unittest.TestCase):
    def test_interrupted_run_leaves_machine_readable_running_state(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            repo_path = root / "repo"
            init_repo(repo_path)
            workers = build_dependency_workers()

            with self.assertRaises(RuntimeError):
                MultiWorkerSupervisorRunner(worker_runner_factory=lambda _spec: CrashRunner()).run(
                    MultiWorkerSupervisorRequest(
                        repo_path=repo_path,
                        base_branch="main",
                        docker_image="agent-swarm-codex-runtime:local",
                        output_root=root / "runs",
                        final_gate_path=root / "reports" / "runtime" / "final_gate.yaml",
                        run_id="interrupted_run",
                        workers=workers,
                    )
                )

            artifact_root = repo_path / ".artifacts" / "interrupted_run"
            run_state = parse_yaml_mapping((artifact_root / "supervisor" / "run_state.yaml").read_text(encoding="utf-8"))
            worker_state = parse_yaml_mapping(
                (artifact_root / "supervisor" / "worker_state.yaml").read_text(encoding="utf-8")
            )

            self.assertEqual(run_state["status"], "RUNNING")
            self.assertEqual(worker_state["workers"]["W01"]["state"], "RUNNING")
            self.assertEqual(worker_state["workers"]["W02"]["state"], "NOT_STARTED")

            dag = DependencyDagValidator().validate(workers)
            plan = RecoveryPlanner().plan_from_artifact_root(
                run_id="resume_run",
                source_run_id="interrupted_run",
                source_artifact_root=artifact_root,
                dag=dag,
                workers_by_id={worker.worker_id: worker for worker in workers},
            )
            self.assertTrue(plan.decision_for("W01").must_rerun_worker)
            self.assertEqual(plan.decision_for("W01").source_state, "RUNNING")

    def test_untrusted_artifact_is_rejected_from_replay(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            repo_path = root / "repo"
            init_repo(repo_path)
            workers = build_dependency_workers()

            result = MultiWorkerSupervisorRunner(
                worker_runner_factory=lambda _spec: DependencyArtifactRuntimeRunner()
            ).run(
                MultiWorkerSupervisorRequest(
                    repo_path=repo_path,
                    base_branch="main",
                    docker_image="agent-swarm-codex-runtime:local",
                    output_root=root / "runs",
                    final_gate_path=root / "reports" / "runtime" / "final_gate.yaml",
                    run_id="success_source_run",
                    workers=workers,
                )
            )

            artifact_lineage_path = result.artifact_lineage_path
            payload = parse_yaml_mapping(artifact_lineage_path.read_text(encoding="utf-8"))
            for artifact in payload["artifacts"]:
                if artifact["artifact_id"] == "W01:agent_result.yaml":
                    artifact["trust_state"] = "UNTRUSTED"
                    break
            artifact_lineage_path.write_text(_dump_yaml(payload), encoding="utf-8")

            dag = DependencyDagValidator().validate(workers)
            plan = RecoveryPlanner().plan_from_artifact_root(
                run_id="replay_run",
                source_run_id="success_source_run",
                source_artifact_root=result.artifact_root,
                dag=dag,
                workers_by_id={worker.worker_id: worker for worker in workers},
            )

            self.assertFalse(plan.can_reuse("W01"))
            self.assertEqual(plan.decision_for("W02").effective_state, "INVALIDATED")
            self.assertEqual(plan.decision_for("W03").effective_state, "INVALIDATED")
            self.assertEqual(plan.decision_for("W04").must_rerun_worker, True)


class DependencyArtifactRuntimeRunner:
    def run(self, request: RealCodexWorkerRequest) -> RealCodexWorkerRunResult:
        from swarm_orchestrator.runtime import RealCodexWorkerValidationRunner

        return RealCodexWorkerValidationRunner(runtime=DependencyArtifactRuntime()).run(request)


def _dump_yaml(payload: dict) -> str:
    from swarm_orchestrator.runtime import dump_yaml

    return dump_yaml(payload)


if __name__ == "__main__":
    unittest.main()
