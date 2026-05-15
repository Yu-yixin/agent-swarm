#!/usr/bin/env bash
set -euo pipefail

repo_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$repo_root"
export PYTHONPATH="$repo_root/src"

summary_dir="$repo_root/.swarm-runs/parallel-subtask-execution-v1-validation"
summary_path="$summary_dir/summary.json"
report_path="$repo_root/reports/runtime/parallel_subtask_execution_v1_report.md"
matrix_path="$repo_root/reports/runtime/parallel_subtask_execution_v1_matrix.yaml"
artifact_root="$repo_root/.artifacts/parallel_subtask_execution"

echo "repo_root=$repo_root"

status_before="$(git -C "$repo_root" status --short --untracked-files=all)"
if [[ -n "$status_before" ]]; then
  echo "git status must be clean before parallel subtask execution validation" >&2
  printf '%s\n' "$status_before" >&2
  exit 1
fi

rm -rf "$summary_dir"
rm -rf "$artifact_root"

python3 - "$repo_root" "$summary_path" "$report_path" "$matrix_path" "$artifact_root" <<'PY'
from __future__ import annotations

import json
import tempfile
import threading
import time
from pathlib import Path
import sys

from swarm_orchestrator.runtime import (
    AcceptanceCheck,
    DeclaredPath,
    ParallelResourceLimits,
    ParallelSubtaskExecutionError,
    ParallelSubtaskExecutionRequest,
    ParallelSubtaskExecutionRunner,
    SubtaskAdapterRequest,
    SubtaskAdapterResult,
    TaskSplitPlan,
    TaskSplitSubtask,
    dump_yaml,
    parse_yaml_mapping,
)
from tests.runtime_test_support import init_repo


repo_root = Path(sys.argv[1])
summary_path = Path(sys.argv[2])
report_path = Path(sys.argv[3])
matrix_path = Path(sys.argv[4])
artifact_root = Path(sys.argv[5])


class ScenarioAdapter:
    def __init__(self, *, scenarios: dict[str, str] | None = None, sleep_seconds: float = 0.0) -> None:
        self._scenarios = scenarios or {}
        self._sleep_seconds = sleep_seconds
        self._lock = threading.Lock()
        self.current_running = 0
        self.max_running = 0
        self.launch_log: list[str] = []

    def execute(self, request: SubtaskAdapterRequest) -> SubtaskAdapterResult:
        scenario = self._scenarios.get(request.subtask.subtask_id, "success")
        with self._lock:
            self.launch_log.append(request.subtask.subtask_id)
            self.current_running += 1
            if self.current_running > self.max_running:
                self.max_running = self.current_running
        try:
            if scenario == "slow":
                time.sleep(self._sleep_seconds)
            elif self._sleep_seconds > 0:
                time.sleep(self._sleep_seconds)

            for artifact in request.subtask.expected_artifacts:
                if scenario == "missing_artifact":
                    continue
                artifact_path = request.context.worktree_path / artifact.normalized
                artifact_path.parent.mkdir(parents=True, exist_ok=True)
                artifact_path.write_text(f"{request.subtask.subtask_id}\n", encoding="utf-8")

            if scenario == "ownership_violation":
                (request.context.worktree_path / "outside.txt").write_text("violation\n", encoding="utf-8")

            if scenario == "adapter_failure":
                return SubtaskAdapterResult(ok=False, failure_reason="worker_runtime_error")
            return SubtaskAdapterResult(ok=True)
        finally:
            with self._lock:
                self.current_running -= 1


def build_subtask(
    subtask_id: str,
    owned_path: str,
    *,
    dependencies: tuple[str, ...] = (),
) -> TaskSplitSubtask:
    owned = DeclaredPath.from_raw(owned_path)
    return TaskSplitSubtask(
        subtask_id=subtask_id,
        role="worker",
        goal=f"Create {owned.render()}",
        owned_paths=(owned,),
        read_paths=(DeclaredPath.from_raw("src/"),),
        dependencies=dependencies,
        expected_artifacts=(owned,),
        acceptance=(AcceptanceCheck(text=f"{owned.render()} exists"),),
    )


def build_accept_plan() -> TaskSplitPlan:
    return TaskSplitPlan(
        schema_version=1,
        task_id="demo_parallel_execution",
        subtasks=(
            build_subtask("write_a", "scripts/a.sh"),
            build_subtask("write_b", "scripts/b.sh"),
            build_subtask("write_c", "reports/runtime/c.md", dependencies=("write_a", "write_b")),
        ),
    )


def build_overlap_plan() -> TaskSplitPlan:
    return TaskSplitPlan(
        schema_version=1,
        task_id="demo_parallel_execution",
        subtasks=(
            build_subtask("write_dir", "scripts/"),
            build_subtask("write_file", "scripts/a.sh"),
        ),
    )


def build_limits(*, max_parallel_workers: int, per_worker_timeout_seconds: float) -> ParallelResourceLimits:
    return ParallelResourceLimits(
        max_parallel_workers=max_parallel_workers,
        per_worker_timeout_seconds=per_worker_timeout_seconds,
        max_log_size_bytes=1024,
        max_artifact_size_bytes=1024,
        kill_policy="mark_failed_after_timeout",
    )


with tempfile.TemporaryDirectory() as temp_dir:
    temp_root = Path(temp_dir)

    accept_repo = temp_root / "accept-repo"
    init_repo(accept_repo)
    accept_adapter = ScenarioAdapter(sleep_seconds=0.03)
    accept_runner = ParallelSubtaskExecutionRunner(adapter=accept_adapter)
    accept_request = ParallelSubtaskExecutionRequest(
        repo_path=accept_repo,
        base_branch="main",
        plan=build_accept_plan(),
        run_id="parallel-subtask-execution-v1-validation",
        output_root=temp_root / "runs",
        artifact_root=artifact_root,
        resource_limits=build_limits(max_parallel_workers=2, per_worker_timeout_seconds=1.0),
    )
    first = accept_runner.run(accept_request)
    first_trace = first.trace_path.read_text(encoding="utf-8")
    second = accept_runner.run(accept_request)

    failure_repo = temp_root / "failure-repo"
    init_repo(failure_repo)
    failure_result = ParallelSubtaskExecutionRunner(
        adapter=ScenarioAdapter(scenarios={"write_a": "missing_artifact"})
    ).run(
        ParallelSubtaskExecutionRequest(
            repo_path=failure_repo,
            base_branch="main",
            plan=build_accept_plan(),
            run_id="parallel-subtask-execution-failure",
            output_root=temp_root / "runs-failure",
            artifact_root=temp_root / "artifacts-failure",
            resource_limits=build_limits(max_parallel_workers=2, per_worker_timeout_seconds=1.0),
        )
    )

    timeout_repo = temp_root / "timeout-repo"
    init_repo(timeout_repo)
    timeout_result = ParallelSubtaskExecutionRunner(
        adapter=ScenarioAdapter(scenarios={"write_a": "slow"}, sleep_seconds=0.05)
    ).run(
        ParallelSubtaskExecutionRequest(
            repo_path=timeout_repo,
            base_branch="main",
            plan=TaskSplitPlan(
                schema_version=1,
                task_id="demo_parallel_timeout",
                subtasks=(build_subtask("write_a", "scripts/a.sh"),),
            ),
            run_id="parallel-subtask-execution-timeout",
            output_root=temp_root / "runs-timeout",
            artifact_root=temp_root / "artifacts-timeout",
            resource_limits=build_limits(max_parallel_workers=1, per_worker_timeout_seconds=0.01),
        )
    )

    overlap_repo = temp_root / "overlap-repo"
    init_repo(overlap_repo)
    overlap_adapter = ScenarioAdapter()
    overlap_rejected = False
    try:
        ParallelSubtaskExecutionRunner(adapter=overlap_adapter).run(
            ParallelSubtaskExecutionRequest(
                repo_path=overlap_repo,
                base_branch="main",
                plan=build_overlap_plan(),
                run_id="parallel-subtask-execution-overlap",
                output_root=temp_root / "runs-overlap",
                artifact_root=temp_root / "artifacts-overlap",
                resource_limits=build_limits(max_parallel_workers=2, per_worker_timeout_seconds=1.0),
            )
        )
    except ParallelSubtaskExecutionError as error:
        overlap_rejected = error.code == "OWNERSHIP_CONFLICT"

    accept_layers = parse_yaml_mapping(second.execution_layers_path.read_text(encoding="utf-8"))
    accept_trace = parse_yaml_mapping(second.trace_path.read_text(encoding="utf-8"))
    accept_gate = parse_yaml_mapping(second.final_gate_path.read_text(encoding="utf-8"))

    checks = {
        "isolated_workspace_required": accept_gate["final_gate"]["isolated_workspace_required"] is True,
        "parallel_layers_verified": second.execution_layers == (("write_a", "write_b"), ("write_c",)),
        "dependency_wait_verified": [entry["layer_index"] for entry in accept_trace["parallel_execution_trace"]["entries"]]
        == [0, 0, 1],
        "ownership_overlap_rejected_before_execution": overlap_rejected and overlap_adapter.launch_log == [],
        "resource_limits_verified": (
            accept_gate["final_gate"]["resource_limits"]["max_parallel_workers"] == 2
            and accept_layers["execution_layers"]["resource_limits"]["per_worker_timeout_seconds"] == 1.0
            and accept_layers["execution_layers"]["resource_limits"]["max_log_size_bytes"] == 1024
            and accept_layers["execution_layers"]["resource_limits"]["max_artifact_size_bytes"] == 1024
        ),
        "worker_timeout_verified": timeout_result.records[0].reason == "worker_timeout",
        "failure_skip_behavior_verified": (
            failure_result.status == "REJECT"
            and failure_result.failed_subtasks == ("write_a",)
            and failure_result.skipped_subtasks == ("write_c",)
        ),
        "deterministic_trace_verified": second.trace_path.read_text(encoding="utf-8") == first_trace,
        "max_workers_respected": accept_gate["final_gate"]["max_workers_respected"] is True and accept_adapter.max_running <= 2,
    }
    passed = second.status == "ACCEPT" and all(checks.values())

summary = {
    "passed": passed,
    "phase": "parallel_subtask_execution_v1",
    "task_id": second.task_id,
    "checks": checks,
    "accept_status": second.status,
    "failure_status": failure_result.status,
    "timeout_status": timeout_result.status,
    "artifacts": [
        str((artifact_root / "supervisor" / "execution_layers.yaml").relative_to(repo_root)),
        str((artifact_root / "supervisor" / "parallel_execution_trace.yaml").relative_to(repo_root)),
        str((artifact_root / "supervisor" / "subtask_results.yaml").relative_to(repo_root)),
        str((artifact_root / "supervisor" / "final_gate.yaml").relative_to(repo_root)),
        str(summary_path.relative_to(repo_root)),
        str(report_path.relative_to(repo_root)),
        str(matrix_path.relative_to(repo_root)),
    ],
}
summary_path.parent.mkdir(parents=True, exist_ok=True)
summary_path.write_text(json.dumps(summary, indent=2, sort_keys=True) + "\n", encoding="utf-8")

report_lines = [
    "# Parallel Subtask Execution V1 Validation",
    "",
    "## Result",
    "",
    f"- passed: {str(passed).lower()}",
    f"- isolated_workspace_required: {str(checks['isolated_workspace_required']).lower()}",
    f"- parallel_layers_verified: {str(checks['parallel_layers_verified']).lower()}",
    f"- dependency_wait_verified: {str(checks['dependency_wait_verified']).lower()}",
    f"- ownership_overlap_rejected_before_execution: {str(checks['ownership_overlap_rejected_before_execution']).lower()}",
    f"- resource_limits_verified: {str(checks['resource_limits_verified']).lower()}",
    f"- worker_timeout_verified: {str(checks['worker_timeout_verified']).lower()}",
    f"- failure_skip_behavior_verified: {str(checks['failure_skip_behavior_verified']).lower()}",
    f"- deterministic_trace_verified: {str(checks['deterministic_trace_verified']).lower()}",
    f"- max_workers_respected: {str(checks['max_workers_respected']).lower()}",
    "",
    "## Command",
    "",
    "```bash",
    "scripts/run_parallel_subtask_execution_v1_validation.sh",
    "```",
    "",
    "## Artifacts",
    "",
    f"- {(artifact_root / 'supervisor' / 'execution_layers.yaml').relative_to(repo_root)}",
    f"- {(artifact_root / 'supervisor' / 'parallel_execution_trace.yaml').relative_to(repo_root)}",
    f"- {(artifact_root / 'supervisor' / 'subtask_results.yaml').relative_to(repo_root)}",
    f"- {(artifact_root / 'supervisor' / 'final_gate.yaml').relative_to(repo_root)}",
    f"- {summary_path.relative_to(repo_root)}",
    f"- {report_path.relative_to(repo_root)}",
    f"- {matrix_path.relative_to(repo_root)}",
]
report_path.parent.mkdir(parents=True, exist_ok=True)
report_path.write_text("\n".join(report_lines) + "\n", encoding="utf-8")

matrix_payload = {
    "parallel_subtask_execution_v1_validation": {
        "passed": passed,
        "task_id": second.task_id,
        "checks": checks,
        "required_artifacts": summary["artifacts"],
        "final_gate_status": accept_gate["final_gate"]["status"],
        "execution_layers": [list(layer) for layer in second.execution_layers],
    }
}
matrix_path.write_text(dump_yaml(matrix_payload), encoding="utf-8")
PY

status_after="$(git -C "$repo_root" status --short --untracked-files=all)"
if [[ -n "$status_after" ]]; then
  echo "git status must be clean after parallel subtask execution validation" >&2
  printf '%s\n' "$status_after" >&2
  exit 1
fi

echo "summary_json=$summary_path"
echo "report_md=$report_path"
echo "matrix_yaml=$matrix_path"
