#!/usr/bin/env bash
set -euo pipefail

repo_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$repo_root"

current_branch="$(git branch --show-current)"
output_root="$repo_root/.swarm-runs/failure-recovery-v1-validation"
final_gate_path="$repo_root/reports/runtime/final_gate.yaml"
scenario_final_gate_path="$output_root/final_gate.yaml"
matrix_path="$repo_root/reports/runtime/recovery_validation_matrix.yaml"
report_path="$repo_root/reports/runtime/failure_recovery_v1_report.md"
summary_path="$output_root/failure_recovery_summary.json"
real_worker_log="$output_root/real_worker_validation.log"
real_worker_script_timeout_seconds="${REAL_WORKER_SCRIPT_TIMEOUT_SECONDS:-420}"

rm -rf "$output_root"
mkdir -p "$output_root"

echo "repo_root=$repo_root"
echo "branch=$current_branch"
echo "output_root=$output_root"

status_before="$(git -C "$repo_root" status --short --untracked-files=all)"
if [[ -n "$status_before" ]]; then
  echo "git status must be clean before replay" >&2
  printf '%s\n' "$status_before" >&2
  exit 1
fi

echo "== unit tests =="
PYTHONPATH=src python3 -m unittest discover -s tests -v

echo "== failure recovery scenarios =="
PYTHONPATH=src python3 - <<'PY' "$repo_root" "$output_root" "$scenario_final_gate_path" "$summary_path"
from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path

from swarm_orchestrator.runtime import (
    ArtifactDependency,
    MultiWorkerSupervisorRequest,
    MultiWorkerSupervisorRunner,
    RecoveryPlanner,
    RealCodexWorkerRequest,
    RealCodexWorkerRunResult,
    RealCodexWorkerValidationRunner,
    SupervisorWorkerSpec,
    dump_yaml,
    parse_yaml_mapping,
)
from swarm_orchestrator.runtime.dependency_dag import DependencyDagValidator

from tests.runtime_test_support import DependencyArtifactRuntime, init_repo


repo_root = Path(sys.argv[1]).resolve()
output_root = Path(sys.argv[2]).resolve()
final_gate_path = Path(sys.argv[3]).resolve()
summary_path = Path(sys.argv[4]).resolve()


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


class RecordingDependencyRuntime(DependencyArtifactRuntime):
    def __init__(self, *, launch_log: list[str], scenario: str = "success") -> None:
        super().__init__(scenario=scenario)
        self._launch_log = launch_log

    def launch(self, launch):
        self._launch_log.append(launch.request.worker_id)
        return super().launch(launch)


validation_root = output_root / "scenario-repo"
if validation_root.exists():
    shutil.rmtree(validation_root)
repo_path = validation_root / "repo"
init_repo(repo_path)
workers = build_dependency_workers()
planner = RecoveryPlanner()
dag = DependencyDagValidator().validate(workers)
workers_by_id = {worker.worker_id: worker for worker in workers}


single_failure = MultiWorkerSupervisorRunner(
    worker_runner_factory=lambda _spec: RealCodexWorkerValidationRunner(
        runtime=DependencyArtifactRuntime(scenario="dirty_worktree")
    )
).run(
    MultiWorkerSupervisorRequest(
        repo_path=repo_path,
        base_branch="main",
        docker_image="agent-swarm-codex-runtime:local",
        output_root=validation_root / "single-failure-runs",
        final_gate_path=validation_root / "single_failure_final_gate.yaml",
        run_id="single_worker_failure",
        workers=[workers[0]],
    )
)

failed_source = MultiWorkerSupervisorRunner(
    worker_runner_factory=lambda spec: RealCodexWorkerValidationRunner(
        runtime=DependencyArtifactRuntime(scenario="dirty_worktree" if spec.worker_id == "W02" else "success")
    )
).run(
    MultiWorkerSupervisorRequest(
        repo_path=repo_path,
        base_branch="main",
        docker_image="agent-swarm-codex-runtime:local",
        output_root=validation_root / "failed-source-runs",
        final_gate_path=validation_root / "failed_source_final_gate.yaml",
        run_id="failed_source_run",
        workers=workers,
    )
)

try:
    MultiWorkerSupervisorRunner(worker_runner_factory=lambda _spec: CrashRunner()).run(
        MultiWorkerSupervisorRequest(
            repo_path=repo_path,
            base_branch="main",
            docker_image="agent-swarm-codex-runtime:local",
            output_root=validation_root / "interrupted-runs",
            final_gate_path=validation_root / "interrupted_final_gate.yaml",
            run_id="interrupted_run",
            workers=workers,
        )
    )
except RuntimeError:
    pass

interrupted_artifact_root = repo_path / ".artifacts" / "interrupted_run"
interrupted_run_state = parse_yaml_mapping(
    (interrupted_artifact_root / "supervisor" / "run_state.yaml").read_text(encoding="utf-8")
)
interrupted_worker_state = parse_yaml_mapping(
    (interrupted_artifact_root / "supervisor" / "worker_state.yaml").read_text(encoding="utf-8")
)
interrupted_plan = planner.plan_from_artifact_root(
    run_id="resume_run",
    source_run_id="interrupted_run",
    source_artifact_root=interrupted_artifact_root,
    dag=dag,
    workers_by_id=workers_by_id,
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
        output_root=validation_root / "replay-runs",
        final_gate_path=final_gate_path,
        run_id="replay_run",
        replay_from_run_id="failed_source_run",
        workers=workers,
    )
)

success_source = MultiWorkerSupervisorRunner(
    worker_runner_factory=lambda _spec: RealCodexWorkerValidationRunner(runtime=DependencyArtifactRuntime())
).run(
    MultiWorkerSupervisorRequest(
        repo_path=repo_path,
        base_branch="main",
        docker_image="agent-swarm-codex-runtime:local",
        output_root=validation_root / "success-source-runs",
        final_gate_path=validation_root / "success_source_final_gate.yaml",
        run_id="success_source_run",
        workers=workers,
    )
)

invalidated_lineage = parse_yaml_mapping(success_source.artifact_lineage_path.read_text(encoding="utf-8"))
for artifact in invalidated_lineage["artifacts"]:
    if artifact["artifact_id"] == "W01:agent_result.yaml":
        artifact["trust_state"] = "UNTRUSTED"
        break
success_source.artifact_lineage_path.write_text(dump_yaml(invalidated_lineage), encoding="utf-8")
invalidated_plan = planner.plan_from_artifact_root(
    run_id="invalidated_replay",
    source_run_id="success_source_run",
    source_artifact_root=success_source.artifact_root,
    dag=dag,
    workers_by_id=workers_by_id,
)

failed_decision = parse_yaml_mapping(failed_source.recovery_decision_path.read_text(encoding="utf-8"))
replay_trace = parse_yaml_mapping(replay.replay_execution_trace_path.read_text(encoding="utf-8"))
replay_final_gate = parse_yaml_mapping(replay.final_gate_path.read_text(encoding="utf-8"))

summary = {
    "branch": subprocess.run(
        ["git", "branch", "--show-current"],
        check=True,
        capture_output=True,
        text=True,
        cwd=repo_root,
    ).stdout.strip(),
    "scenario_results": {
        "single_worker_failure": (
            single_failure.workers["W01"].worker_state == "FAILED_UNTRUSTED"
            and single_failure.workers["W01"].artifact_trust_state == "UNTRUSTED"
        ),
        "upstream_failure_blocking": (
            failed_source.workers["W04"].worker_state == "BLOCKED_UPSTREAM"
            and failed_decision["summary"]["blocked_workers"] == ["W04"]
        ),
        "interrupted_run_resume": (
            interrupted_run_state["status"] == "RUNNING"
            and interrupted_worker_state["workers"]["W01"]["state"] == "RUNNING"
            and interrupted_plan.decision_for("W01").must_rerun_worker
        ),
        "trusted_partial_replay": replay.passed and launch_log == ["W02", "W04"] and replay_trace["reused_workers"] == ["W01", "W03"],
        "invalidated_artifact_rejection": (
            not invalidated_plan.can_reuse("W01")
            and invalidated_plan.decision_for("W02").effective_state == "INVALIDATED"
            and invalidated_plan.decision_for("W03").effective_state == "INVALIDATED"
        ),
        "clean_replay_after_failure": (
            replay.cleanup.git_status_clean
            and not replay.cleanup.orphan_worktrees
            and not replay.cleanup.temp_prompt_files
        ),
    },
    "required_outputs": {
        "final_gate.yaml": str(replay.final_gate_path),
        "recovery_decision.yaml": str(replay.recovery_decision_path),
        "artifact_lineage.yaml": str(replay.artifact_lineage_path),
        "replay_execution_trace.yaml": str(replay.replay_execution_trace_path),
    },
    "evidence": {
        "failed_source_recovery_decision": str(failed_source.recovery_decision_path),
        "interrupted_run_state": str(interrupted_artifact_root / "supervisor" / "run_state.yaml"),
        "replay_trace": str(replay.replay_execution_trace_path),
        "replay_final_gate": str(replay.final_gate_path),
        "replay_final_gate_recovery": replay_final_gate["recovery"],
        "launch_log": launch_log,
    },
}

summary_path.write_text(json.dumps(summary, indent=2, sort_keys=True) + "\n", encoding="utf-8")
print(summary_path)
PY

echo "== real docker validation =="
real_worker_ok=true
echo "real_worker_validation_timeout_seconds=$real_worker_script_timeout_seconds"
if timeout --signal=TERM --kill-after=10 "$real_worker_script_timeout_seconds" \
  env SKIP_UNIT_TESTS=1 REAL_WORKER_TIMEOUT_SECONDS=180 scripts/run_real_worker_validation.sh >"$real_worker_log" 2>&1; then
  real_worker_ok=true
else
  real_worker_ok=false
fi
printf 'real_worker_validation=%s\n' "$real_worker_ok"
printf 'real_worker_log=%s\n' "$real_worker_log"

cp "$scenario_final_gate_path" "$final_gate_path"

python3 - <<'PY' "$summary_path" "$matrix_path" "$report_path" "$repo_root" "$current_branch" "$real_worker_log" "$real_worker_ok" "$final_gate_path"
from __future__ import annotations

import json
import sys
from pathlib import Path


summary_path = Path(sys.argv[1]).resolve()
matrix_path = Path(sys.argv[2]).resolve()
report_path = Path(sys.argv[3]).resolve()
repo_root = Path(sys.argv[4]).resolve()
current_branch = sys.argv[5]
real_worker_log = Path(sys.argv[6]).resolve()
real_worker_ok = sys.argv[7] == "true"
final_gate_path = Path(sys.argv[8]).resolve()

summary = json.loads(summary_path.read_text(encoding="utf-8"))
scenarios = summary["scenario_results"]
required_outputs = summary["required_outputs"]

matrix_lines = ["validation_cases:"]
for name in (
    "single_worker_failure",
    "upstream_failure_blocking",
    "interrupted_run_resume",
    "trusted_partial_replay",
    "invalidated_artifact_rejection",
    "clean_replay_after_failure",
):
    observed = "true" if scenarios[name] else "false"
    matrix_lines.extend(
        [
            f"  - id: {name}",
            "    expected: true",
            f"    observed: {observed}",
        ]
    )
matrix_lines.extend(
    [
        "  - id: real_docker_validation",
        "    expected: true",
        f"    observed: {'true' if real_worker_ok else 'false'}",
    ]
)
matrix_path.write_text("\n".join(matrix_lines) + "\n", encoding="utf-8")

output_lines = []
for name, path_text in required_outputs.items():
    path = final_gate_path if name == "final_gate.yaml" else Path(path_text)
    output_lines.append(f"- `{name}`: `{path.relative_to(repo_root) if path.is_relative_to(repo_root) else path}`")

scenario_lines = []
for name, observed in scenarios.items():
    scenario_lines.append(f"- `{name}`: `{'pass' if observed else 'fail'}`")

recovery = summary["evidence"]["replay_final_gate_recovery"]
report_lines = [
    "# Failure Recovery v1 Report",
    "",
    f"- Branch: `{current_branch}`",
    "- Validation scope: `failure-state correctness`",
    "- Runtime freeze: `dependency_dag_v1`, `reactor_artifact_bus_v1`, `multi_worker_orchestration_v1`, `final_gate_v1`",
    "",
    "## Commands",
    "",
    "- `PYTHONPATH=src python3 -m unittest discover -s tests -v`",
    "- `scripts/run_failure_recovery_validation.sh`",
    "- `scripts/run_real_worker_validation.sh`",
    "",
    "## Scenario Matrix",
    "",
    *scenario_lines,
    f"- `real_docker_validation`: `{'pass' if real_worker_ok else 'fail'}`",
    "",
    "## Replay Evidence",
    "",
    f"- `reusable_workers={recovery['reusable_workers']}`",
    f"- `rerun_workers={recovery['rerun_workers']}`",
    f"- `blocked_workers={recovery['blocked_workers']}`",
    f"- `launch_log={summary['evidence']['launch_log']}`",
    "",
    "## Required Outputs",
    "",
    *output_lines,
    "",
    "## Real Docker Log",
    "",
    f"- `{real_worker_log.relative_to(repo_root) if real_worker_log.is_relative_to(repo_root) else real_worker_log}`",
    "",
]
report_path.write_text("\n".join(report_lines), encoding="utf-8")
PY

if [[ "$real_worker_ok" != "true" ]]; then
  echo "real Docker validation failed" >&2
  exit 1
fi

echo "== required outputs =="
python3 - <<'PY' "$summary_path" "$final_gate_path"
import json
import sys
from pathlib import Path

summary = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
final_gate_path = Path(sys.argv[2]).resolve()
for name, path in summary["required_outputs"].items():
    if name == "final_gate.yaml":
        print(f"{name}={final_gate_path}")
        continue
    print(f"{name}={path}")
PY

echo "== git cleanliness =="
status_output="$(git -C "$repo_root" status --short --untracked-files=all)"
printf '%s\n' "$status_output"
if [[ -n "$status_output" ]]; then
  echo "failure recovery validation left the repo dirty" >&2
  exit 1
fi
