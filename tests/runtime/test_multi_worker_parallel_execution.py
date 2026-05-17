from __future__ import annotations

from dataclasses import dataclass
import tempfile
import threading
import time
from pathlib import Path
import unittest

from swarm_orchestrator.runtime import (
    DEFAULT_SYSTEM_PARALLEL_WORKER_LIMIT,
    ArtifactDependency,
    MultiWorkerSupervisorRequest,
    MultiWorkerSupervisorRunner,
    RuntimeFailureCode,
    SupervisorWorkerSpec,
    dump_yaml,
    parse_yaml_mapping,
)

from tests.runtime_test_support import init_repo


@dataclass(slots=True)
class FakeWorkerRunResult:
    ok: bool
    failure_code: RuntimeFailureCode | None
    failure_reason: str | None
    artifact_path: Path
    codex_exit_code: int | None
    container_exit_code: int | None
    validation_report_path: Path
    worker_commit_count: int | None
    worker_head_sha: str | None


@dataclass(slots=True)
class WorkerScenario:
    sleep_seconds: float = 0.0
    fail: bool = False
    produced_artifacts: tuple[str, ...] = ()


class WorkerExecutionProbe:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self.current_running = 0
        self.max_running = 0
        self.start_times: dict[str, float] = {}
        self.end_times: dict[str, float] = {}
        self.dependency_inputs: dict[str, tuple[str, ...]] = {}
        self.completion_order: list[str] = []

    def record_start(self, worker_id: str, dependency_input_dir: Path | None) -> None:
        dependency_inputs: tuple[str, ...] = ()
        if dependency_input_dir is not None and dependency_input_dir.exists():
            dependency_inputs = tuple(
                sorted(
                    str(path.relative_to(dependency_input_dir))
                    for path in dependency_input_dir.rglob("*")
                    if path.is_file()
                )
            )
        with self._lock:
            self.start_times[worker_id] = time.perf_counter()
            self.dependency_inputs[worker_id] = dependency_inputs
            self.current_running += 1
            if self.current_running > self.max_running:
                self.max_running = self.current_running

    def record_finish(self, worker_id: str) -> None:
        with self._lock:
            self.end_times[worker_id] = time.perf_counter()
            self.completion_order.append(worker_id)
            self.current_running -= 1


class FakeWorkerRunner:
    def __init__(
        self,
        *,
        probe: WorkerExecutionProbe,
        scenarios: dict[str, WorkerScenario] | None = None,
    ) -> None:
        self._probe = probe
        self._scenarios = scenarios or {}

    def run(self, request) -> FakeWorkerRunResult:
        scenario = self._scenarios.get(request.worker_id, WorkerScenario())
        worker_root = request.output_root / request.task_id
        worker_root.mkdir(parents=True, exist_ok=True)
        worker_head_sha = f"sha-{request.worker_id}"

        self._probe.record_start(request.worker_id, request.dependency_input_host_path)
        try:
            if scenario.sleep_seconds > 0:
                time.sleep(scenario.sleep_seconds)

            artifact_path = worker_root / request.expected_artifact_name
            artifact_payload = {
                "status": "success",
                "worker_id": request.worker_id,
                "task_id": request.task_id,
                "commit_sha": worker_head_sha,
                "summary": f"Completed {request.worker_id}",
                "artifacts": [request.expected_artifact_name, *scenario.produced_artifacts],
            }
            artifact_path.write_text(dump_yaml(artifact_payload), encoding="utf-8")
            verification_payload = {
                "schema_version": "v1",
                "worker_id": request.worker_id,
                "task_id": request.task_id,
                "status": "failure" if scenario.fail else "success",
                "checks": {
                    "artifact_contract_valid": True,
                    "git_clean": True,
                    "allowed_paths_only": True,
                    "cleanup_invariants_passed": True,
                },
                "tests": {
                    "command": None,
                    "passed": not scenario.fail,
                    "count": 0,
                },
                "failures": (
                    [{"code": RuntimeFailureCode.CODEX_EXEC_FAILURE.value, "message": "simulated failure"}]
                    if scenario.fail
                    else []
                ),
            }
            (worker_root / "verification.yaml").write_text(dump_yaml(verification_payload), encoding="utf-8")
            metrics_payload = {
                "schema_version": "v1",
                "worker_id": request.worker_id,
                "task_id": request.task_id,
                "duration_ms": {
                    "total": 1,
                    "container_startup": 0,
                    "codex_exec": 1,
                    "artifact_collection": 0,
                },
                "artifact_bytes": {
                    "agent_result": 0,
                    "verification": 0,
                    "metrics": 0,
                },
                "exit_codes": {
                    "codex": 9 if scenario.fail else 0,
                    "container": 0,
                },
            }
            (worker_root / "metrics.yaml").write_text(dump_yaml(metrics_payload), encoding="utf-8")
            for artifact_name in scenario.produced_artifacts:
                (worker_root / artifact_name).write_text(f"{request.worker_id}:{artifact_name}\n", encoding="utf-8")

            validation_report_path = worker_root / "worker-result.json"
            validation_report_path.write_text(
                (
                    "{"
                    f"\"ok\": {str(not scenario.fail).lower()}, "
                    "\"worker_commit_count\": 0"
                    "}\n"
                ),
                encoding="utf-8",
            )

            return FakeWorkerRunResult(
                ok=not scenario.fail,
                failure_code=RuntimeFailureCode.CODEX_EXEC_FAILURE if scenario.fail else None,
                failure_reason="simulated failure" if scenario.fail else None,
                artifact_path=artifact_path,
                codex_exit_code=9 if scenario.fail else 0,
                container_exit_code=0,
                validation_report_path=validation_report_path,
                worker_commit_count=0,
                worker_head_sha=None,
            )
        finally:
            self._probe.record_finish(request.worker_id)


def build_worker(
    worker_id: str,
    *,
    depends_on: tuple[str, ...] = (),
    consumes: tuple[ArtifactDependency, ...] = (),
    produces: tuple[str, ...] = (),
) -> SupervisorWorkerSpec:
    return SupervisorWorkerSpec(
        worker_id=worker_id,
        task_id=worker_id.lower(),
        branch=f"worker/{worker_id.lower()}",
        prompt=f"Run {worker_id}",
        depends_on=depends_on,
        consumes=consumes,
        produces=produces,
    )


class MultiWorkerParallelExecutionTests(unittest.TestCase):
    def test_parallel_execution_false_preserves_serial_execution(self) -> None:
        probe = WorkerExecutionProbe()
        result, _repo_path = self._run_request(
            workers=[
                build_worker("A"),
                build_worker("B", depends_on=("A",)),
                build_worker("C", depends_on=("A",)),
            ],
            probe=probe,
            scenarios={
                "A": WorkerScenario(sleep_seconds=0.01),
                "B": WorkerScenario(sleep_seconds=0.05),
                "C": WorkerScenario(sleep_seconds=0.05),
            },
            parallel_execution=False,
        )

        self.assertTrue(result.passed)
        self.assertEqual(probe.max_running, 1)
        self.assertTrue(result.run_state_path.exists())
        self.assertTrue(result.worker_state_path.exists())
        self.assertTrue(result.artifact_lineage_path.exists())

    def test_planner_layers_drive_same_layer_parallelism_without_cross_layer_leakage(self) -> None:
        probe = WorkerExecutionProbe()
        result, _repo_path = self._run_request(
            workers=[
                build_worker("A"),
                build_worker("B", depends_on=("A",)),
                build_worker("C", depends_on=("A",)),
                build_worker("D", depends_on=("A",)),
                build_worker("E", depends_on=("B", "C", "D")),
            ],
            probe=probe,
            scenarios={
                "B": WorkerScenario(sleep_seconds=0.05),
                "C": WorkerScenario(sleep_seconds=0.05),
                "D": WorkerScenario(sleep_seconds=0.05),
            },
        )

        self.assertTrue(result.passed)
        self.assertEqual(result.execution_layers, (("A",), ("B", "C", "D"), ("E",)))
        self.assertGreaterEqual(probe.max_running, 2)
        self.assertLess(max(probe.start_times["B"], probe.start_times["C"], probe.start_times["D"]), min(probe.end_times["B"], probe.end_times["C"], probe.end_times["D"]))
        self.assertGreaterEqual(
            probe.start_times["E"],
            max(probe.end_times["B"], probe.end_times["C"], probe.end_times["D"]),
        )

        artifact_lineage = parse_yaml_mapping(result.artifact_lineage_path.read_text(encoding="utf-8"))
        producers = []
        for artifact in artifact_lineage["artifacts"]:
            producer = artifact["producer_worker"]
            if not producers or producers[-1] != producer:
                producers.append(producer)
        self.assertEqual(producers[:5], ["A", "B", "C", "D", "E"])

    def test_system_parallel_worker_limit_caps_same_layer_concurrency(self) -> None:
        probe = WorkerExecutionProbe()
        workers = [build_worker(f"W{index:02d}") for index in range(10)]
        result, _repo_path = self._run_request(
            workers=workers,
            probe=probe,
            scenarios={worker.worker_id: WorkerScenario(sleep_seconds=0.05) for worker in workers},
            system_parallel_worker_limit=4,
        )

        self.assertTrue(result.passed)
        self.assertGreaterEqual(probe.max_running, 2)
        self.assertLessEqual(probe.max_running, 4)

    def test_same_layer_workers_only_see_previous_layer_snapshot(self) -> None:
        probe = WorkerExecutionProbe()
        shared_artifact = "shared.txt"
        result, _repo_path = self._run_request(
            workers=[
                build_worker("A", produces=(shared_artifact,)),
                build_worker(
                    "B",
                    depends_on=("A",),
                    consumes=(ArtifactDependency(worker_id="A", artifact=shared_artifact),),
                ),
                build_worker(
                    "C",
                    depends_on=("A",),
                    consumes=(ArtifactDependency(worker_id="A", artifact=shared_artifact),),
                ),
            ],
            probe=probe,
            scenarios={
                "B": WorkerScenario(sleep_seconds=0.05),
                "C": WorkerScenario(sleep_seconds=0.05),
                "A": WorkerScenario(produced_artifacts=(shared_artifact,)),
            },
        )

        self.assertTrue(result.passed)
        self.assertEqual(probe.dependency_inputs["B"], ("A/shared.txt",))
        self.assertEqual(probe.dependency_inputs["C"], ("A/shared.txt",))
        self.assertNotIn("B/shared.txt", probe.dependency_inputs["C"])
        self.assertNotIn("C/shared.txt", probe.dependency_inputs["B"])

    def test_failed_same_layer_worker_blocks_all_downstream_layers(self) -> None:
        probe = WorkerExecutionProbe()
        result, _repo_path = self._run_request(
            workers=[
                build_worker("A"),
                build_worker("B", depends_on=("A",)),
                build_worker("C", depends_on=("A",)),
                build_worker("D", depends_on=("C",)),
            ],
            probe=probe,
            scenarios={
                "B": WorkerScenario(sleep_seconds=0.05, fail=True),
                "C": WorkerScenario(sleep_seconds=0.05),
            },
        )

        self.assertFalse(result.passed)
        self.assertEqual(result.status, "failure")
        self.assertEqual(result.workers["B"].status, "failure")
        self.assertEqual(result.workers["C"].status, "success")
        self.assertEqual(result.workers["D"].status, "blocked")
        self.assertNotIn("D", probe.start_times)

    def _run_request(
        self,
        *,
        workers: list[SupervisorWorkerSpec],
        probe: WorkerExecutionProbe,
        scenarios: dict[str, WorkerScenario] | None = None,
        parallel_execution: bool = True,
        system_parallel_worker_limit: int | None = None,
    ) -> tuple[object, Path]:
        temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(temp_dir.cleanup)
        root = Path(temp_dir.name)
        repo_path = root / "repo"
        init_repo(repo_path)

        runner = MultiWorkerSupervisorRunner(
            worker_runner_factory=lambda _spec: FakeWorkerRunner(
                probe=probe,
                scenarios=scenarios,
            )
        )
        result = runner.run(
            MultiWorkerSupervisorRequest(
                repo_path=repo_path,
                base_branch="main",
                docker_image="agent-swarm-codex-runtime:local",
                output_root=root / "runs",
                artifact_root=root / ".artifacts" / "multi-worker-parallel-execution-test",
                final_gate_path=root / "reports" / "runtime" / "final_gate.yaml",
                run_id="multi-worker-parallel-execution-test",
                workers=workers,
                parallel_execution=parallel_execution,
                system_parallel_worker_limit=system_parallel_worker_limit,
            )
        )
        return result, repo_path


class MultiWorkerParallelExecutionConstantTests(unittest.TestCase):
    def test_default_system_parallel_worker_limit_is_four(self) -> None:
        self.assertEqual(DEFAULT_SYSTEM_PARALLEL_WORKER_LIMIT, 4)


if __name__ == "__main__":
    unittest.main()
