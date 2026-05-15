#!/usr/bin/env bash
set -euo pipefail

repo_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$repo_root"
export PYTHONPATH="$repo_root/src"

current_branch="$(git branch --show-current)"
output_root="$repo_root/.swarm-runs/partial-replay-hardening-validation"
matrix_path="$repo_root/reports/runtime/partial_replay_hardening_matrix.yaml"
report_path="$repo_root/reports/runtime/partial_replay_hardening_report.md"
summary_path="$output_root/partial_replay_hardening_summary.json"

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

echo "== focused unit tests =="
python3 -m unittest \
  tests.runtime.recovery.test_failure_recovery \
  tests.runtime.replay.test_recovery_planner \
  tests.runtime.replay.test_replay_hardening \
  tests.runtime.state.test_recovery_state \
  -v

echo "== partial replay hardening scenarios =="
python3 - <<'PY' "$output_root" "$summary_path"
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
    RealCodexWorkerValidationRunner,
    SupervisorWorkerSpec,
    dump_yaml,
    parse_yaml_mapping,
)
from swarm_orchestrator.runtime.dependency_dag import DependencyDagValidator

from tests.runtime_test_support import DependencyArtifactRuntime, init_repo


output_root = Path(sys.argv[1]).resolve()
summary_path = Path(sys.argv[2]).resolve()
scenario_root = output_root / "scenario-repo"
if scenario_root.exists():
    shutil.rmtree(scenario_root)
repo_path = scenario_root / "repo"
init_repo(repo_path)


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


def run_supervisor(
    *,
    run_id: str,
    output_dirname: str,
    workers: list[SupervisorWorkerSpec],
    replay_from_run_id: str | None = None,
    runtime_factory=None,
):
    if runtime_factory is None:
        runtime_factory = lambda _spec: RealCodexWorkerValidationRunner(runtime=DependencyArtifactRuntime())
    return MultiWorkerSupervisorRunner(worker_runner_factory=runtime_factory).run(
        MultiWorkerSupervisorRequest(
            repo_path=repo_path,
            base_branch="main",
            docker_image="agent-swarm-codex-runtime:local",
            output_root=scenario_root / output_dirname,
            final_gate_path=scenario_root / f"{run_id}_final_gate.yaml",
            run_id=run_id,
            replay_from_run_id=replay_from_run_id,
            workers=workers,
        )
    )


workers = build_dependency_workers()
dag = DependencyDagValidator().validate(workers)
workers_by_id = {worker.worker_id: worker for worker in workers}
planner = RecoveryPlanner()

failed_source = run_supervisor(
    run_id="failed_source_run",
    output_dirname="failed-source-runs",
    workers=workers,
    runtime_factory=lambda spec: RealCodexWorkerValidationRunner(
        runtime=DependencyArtifactRuntime(scenario="dirty_worktree" if spec.worker_id == "W02" else "success")
    ),
)
failed_source_files = {
    name: (failed_source.artifact_root / "workers" / "W01" / name).read_text(encoding="utf-8")
    for name in ("agent_result.yaml", "base_summary.yaml", "metrics.yaml", "verification.yaml")
}
launch_log_one: list[str] = []
replay_one = run_supervisor(
    run_id="replay_run",
    output_dirname="replay-runs",
    workers=workers,
    replay_from_run_id="failed_source_run",
    runtime_factory=lambda _spec: RealCodexWorkerValidationRunner(
        runtime=RecordingDependencyRuntime(launch_log=launch_log_one)
    ),
)
launch_log_two: list[str] = []
replay_two = run_supervisor(
    run_id="replay_repeat_run",
    output_dirname="replay-repeat-runs",
    workers=workers,
    replay_from_run_id="failed_source_run",
    runtime_factory=lambda _spec: RealCodexWorkerValidationRunner(
        runtime=RecordingDependencyRuntime(launch_log=launch_log_two)
    ),
)
failed_source_files_after = {
    name: (failed_source.artifact_root / "workers" / "W01" / name).read_text(encoding="utf-8")
    for name in ("agent_result.yaml", "base_summary.yaml", "metrics.yaml", "verification.yaml")
}

replay_trace_one = parse_yaml_mapping(replay_one.replay_execution_trace_path.read_text(encoding="utf-8"))
replay_trace_two = parse_yaml_mapping(replay_two.replay_execution_trace_path.read_text(encoding="utf-8"))

def normalized_trace(payload: dict[str, object]) -> dict[str, object]:
    return {
        "execution_layers": payload["execution_layers"],
        "reused_workers": payload["reused_workers"],
        "rerun_workers": payload["rerun_workers"],
        "blocked_workers": payload["blocked_workers"],
        "artifact_reuse": payload["artifact_reuse"],
    }


lineage_source = run_supervisor(
    run_id="lineage_source_run",
    output_dirname="lineage-source-runs",
    workers=workers,
)
lineage_payload = parse_yaml_mapping(lineage_source.artifact_lineage_path.read_text(encoding="utf-8"))
for artifact in lineage_payload["artifacts"]:
    if artifact["artifact_id"] == "W01:base_summary.yaml":
        artifact["path"] = str(
            lineage_source.artifact_root / "workers" / "W02" / "analysis_a.yaml"
        )
        break
lineage_source.artifact_lineage_path.write_text(dump_yaml(lineage_payload), encoding="utf-8")
lineage_plan = planner.plan_from_artifact_root(
    run_id="lineage_replay",
    source_run_id="lineage_source_run",
    source_artifact_root=lineage_source.artifact_root,
    dag=dag,
    workers_by_id=workers_by_id,
    current_frozen_base_ref=lineage_source.frozen_base_ref,
)

untrusted_source = run_supervisor(
    run_id="untrusted_source_run",
    output_dirname="untrusted-source-runs",
    workers=workers,
)
untrusted_payload = parse_yaml_mapping(untrusted_source.artifact_lineage_path.read_text(encoding="utf-8"))
for artifact in untrusted_payload["artifacts"]:
    if artifact["artifact_id"] == "W01:agent_result.yaml":
        artifact["trust_state"] = "UNTRUSTED"
        break
untrusted_source.artifact_lineage_path.write_text(dump_yaml(untrusted_payload), encoding="utf-8")
untrusted_plan = planner.plan_from_artifact_root(
    run_id="untrusted_replay",
    source_run_id="untrusted_source_run",
    source_artifact_root=untrusted_source.artifact_root,
    dag=dag,
    workers_by_id=workers_by_id,
    current_frozen_base_ref=untrusted_source.frozen_base_ref,
)

stale_source = run_supervisor(
    run_id="stale_source_run",
    output_dirname="stale-source-runs",
    workers=workers,
)
readme_path = repo_path / "README.md"
readme_path.write_text(readme_path.read_text(encoding="utf-8") + "stale-base-advance\n", encoding="utf-8")
subprocess.run(["git", "-C", repo_path, "add", "README.md"], check=True)
subprocess.run(
    ["git", "-C", repo_path, "commit", "-m", "advance main for stale replay validation"],
    check=True,
    capture_output=True,
    text=True,
)
launch_log_stale: list[str] = []
stale_replay = run_supervisor(
    run_id="stale_replay_run",
    output_dirname="stale-replay-runs",
    workers=workers,
    replay_from_run_id="stale_source_run",
    runtime_factory=lambda _spec: RealCodexWorkerValidationRunner(
        runtime=RecordingDependencyRuntime(launch_log=launch_log_stale)
    ),
)
stale_decision = parse_yaml_mapping(stale_replay.recovery_decision_path.read_text(encoding="utf-8"))
stale_trace = parse_yaml_mapping(stale_replay.replay_execution_trace_path.read_text(encoding="utf-8"))

scenario_repo_status = subprocess.run(
    ["git", "-C", repo_path, "status", "--short", "--untracked-files=all"],
    check=True,
    capture_output=True,
    text=True,
).stdout

summary = {
    "branch": subprocess.run(
        ["git", "branch", "--show-current"],
        check=True,
        capture_output=True,
        text=True,
        cwd=repo_path,
    ).stdout.strip(),
    "scenario_results": {
        "stale_artifact_rejected": (
            stale_decision["summary"]["reusable_workers"] == []
            and stale_trace["reused_workers"] == []
            and launch_log_stale == ["W01", "W02", "W03", "W04"]
        ),
        "untrusted_artifact_not_reused": (
            not untrusted_plan.can_reuse("W01")
            and untrusted_plan.decision_for("W02").effective_state == "INVALIDATED"
        ),
        "trusted_artifact_reused_only_when_lineage_matches": (
            replay_one.passed
            and launch_log_one == ["W02", "W04"]
            and replay_trace_one["reused_workers"] == ["W01", "W03"]
            and not lineage_plan.can_reuse("W01")
        ),
        "repeated_replay_trace_stable": (
            launch_log_two == ["W02", "W04"]
            and normalized_trace(replay_trace_one) == normalized_trace(replay_trace_two)
        ),
        "old_run_artifacts_not_mutated": failed_source_files == failed_source_files_after,
        "final_git_status_clean": scenario_repo_status == "",
    },
    "required_outputs": {
        "replay_execution_trace.yaml": str(replay_one.replay_execution_trace_path),
        "recovery_decision.yaml": str(replay_one.recovery_decision_path),
        "partial_replay_hardening_report.md": str((Path.cwd() / "reports" / "runtime" / "partial_replay_hardening_report.md").resolve()),
        "partial_replay_hardening_matrix.yaml": str((Path.cwd() / "reports" / "runtime" / "partial_replay_hardening_matrix.yaml").resolve()),
    },
    "evidence": {
        "source_run_id": "failed_source_run",
        "replay_run_id": "replay_run",
        "launch_log_one": launch_log_one,
        "launch_log_two": launch_log_two,
        "stale_launch_log": launch_log_stale,
        "replay_trace_one": str(replay_one.replay_execution_trace_path),
        "replay_trace_two": str(replay_two.replay_execution_trace_path),
        "stale_recovery_decision": str(stale_replay.recovery_decision_path),
        "lineage_recovery_decision_reason": lineage_plan.decision_for("W01").reason,
        "untrusted_recovery_decision_reason": untrusted_plan.decision_for("W01").reason,
        "stale_recovery_source_ref": stale_decision["source_frozen_base_ref"],
        "stale_recovery_current_ref": stale_decision["current_frozen_base_ref"],
    },
}

summary_path.write_text(json.dumps(summary, indent=2, sort_keys=True) + "\n", encoding="utf-8")
print(summary_path)
PY

python3 - <<'PY' "$summary_path" "$matrix_path" "$report_path" "$repo_root" "$current_branch"
from __future__ import annotations

import json
import sys
from pathlib import Path


summary_path = Path(sys.argv[1]).resolve()
matrix_path = Path(sys.argv[2]).resolve()
report_path = Path(sys.argv[3]).resolve()
repo_root = Path(sys.argv[4]).resolve()
current_branch = sys.argv[5]
summary = json.loads(summary_path.read_text(encoding="utf-8"))
scenarios = summary["scenario_results"]

matrix_lines = ["validation_cases:"]
for name in (
    "stale_artifact_rejected",
    "untrusted_artifact_not_reused",
    "trusted_artifact_reused_only_when_lineage_matches",
    "repeated_replay_trace_stable",
    "old_run_artifacts_not_mutated",
    "final_git_status_clean",
):
    matrix_lines.extend(
        [
            f"  - id: {name}",
            "    expected: true",
            f"    observed: {'true' if scenarios[name] else 'false'}",
        ]
    )
matrix_path.write_text("\n".join(matrix_lines) + "\n", encoding="utf-8")

report_lines = [
    "# Partial Replay Hardening Report",
    "",
    f"- Branch: `{current_branch}`",
    "- Scope: `partial replay hardening v1`",
    "",
    "## Commands",
    "",
    "- `PYTHONPATH=src python3 -m unittest tests.runtime.recovery.test_failure_recovery tests.runtime.replay.test_recovery_planner tests.runtime.replay.test_replay_hardening tests.runtime.state.test_recovery_state -v`",
    "- `scripts/run_partial_replay_hardening_validation.sh`",
    "",
    "## Scenario Matrix",
    "",
    *[f"- `{name}`: `{'pass' if observed else 'fail'}`" for name, observed in scenarios.items()],
    "",
    "## Required Outputs",
    "",
    f"- `reports/runtime/partial_replay_hardening_report.md`",
    f"- `reports/runtime/partial_replay_hardening_matrix.yaml`",
    f"- `{Path(summary['required_outputs']['replay_execution_trace.yaml']).relative_to(repo_root) if Path(summary['required_outputs']['replay_execution_trace.yaml']).is_relative_to(repo_root) else summary['required_outputs']['replay_execution_trace.yaml']}`",
    f"- `{Path(summary['required_outputs']['recovery_decision.yaml']).relative_to(repo_root) if Path(summary['required_outputs']['recovery_decision.yaml']).is_relative_to(repo_root) else summary['required_outputs']['recovery_decision.yaml']}`",
    "",
    "## Evidence",
    "",
    f"- `launch_log_one={summary['evidence']['launch_log_one']}`",
    f"- `launch_log_two={summary['evidence']['launch_log_two']}`",
    f"- `stale_launch_log={summary['evidence']['stale_launch_log']}`",
    f"- `lineage_recovery_decision_reason={summary['evidence']['lineage_recovery_decision_reason']}`",
    f"- `untrusted_recovery_decision_reason={summary['evidence']['untrusted_recovery_decision_reason']}`",
    "",
]
report_path.write_text("\n".join(report_lines), encoding="utf-8")
PY

echo "== required outputs =="
python3 - <<'PY' "$summary_path"
import json
import sys
from pathlib import Path

summary = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
for name, path in summary["required_outputs"].items():
    print(f"{name}={path}")
    if not Path(path).exists():
        raise SystemExit(f"missing required output: {path}")
PY

echo "== git cleanliness =="
status_after="$(git -C "$repo_root" status --short --untracked-files=all)"
printf '%s\n' "$status_after"
if [[ -n "$status_after" ]]; then
  echo "partial replay hardening validation left the repo dirty" >&2
  exit 1
fi
