#!/usr/bin/env bash
set -euo pipefail

repo_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$repo_root"
export PYTHONPATH="$repo_root/src"

summary_path="$repo_root/.swarm-runs/subtask-execution-v1-validation/subtask_execution_summary.json"
report_path="$repo_root/reports/runtime/subtask_execution_v1_report.md"
matrix_path="$repo_root/reports/runtime/subtask_execution_v1_matrix.yaml"
artifact_root="$repo_root/.artifacts/subtask_execution"

echo "repo_root=$repo_root"

status_before="$(git -C "$repo_root" status --short --untracked-files=all)"
if [[ -n "$status_before" ]]; then
  echo "git status must be clean before subtask execution validation" >&2
  printf '%s\n' "$status_before" >&2
  exit 1
fi

rm -rf "$repo_root/.swarm-runs/subtask-execution-v1-validation"
rm -rf "$artifact_root"

python3 - "$repo_root" "$summary_path" "$report_path" "$matrix_path" "$artifact_root" <<'PY'
from __future__ import annotations

import json
import shutil
import tempfile
from pathlib import Path
import sys

from swarm_orchestrator.runtime import (
    AcceptanceCheck,
    DeclaredPath,
    SubtaskAdapterRequest,
    SubtaskAdapterResult,
    SubtaskExecutionRequest,
    SubtaskExecutionRunner,
    TaskSplitPlan,
    TaskSplitSubtask,
    dump_yaml,
    load_task_split_plan,
    parse_yaml_mapping,
)
from tests.runtime_test_support import init_repo


repo_root = Path(sys.argv[1])
summary_path = Path(sys.argv[2])
report_path = Path(sys.argv[3])
matrix_path = Path(sys.argv[4])
artifact_root = Path(sys.argv[5])


class ScenarioAdapter:
    def __init__(self, *, scenario: str, launch_log: list[str]) -> None:
        self._scenario = scenario
        self._launch_log = launch_log

    def execute(self, request: SubtaskAdapterRequest) -> SubtaskAdapterResult:
        self._launch_log.append(request.subtask.subtask_id)

        if request.dependency_input_path is not None and not any(request.dependency_input_path.rglob("*")):
            return SubtaskAdapterResult(ok=False, failure_reason="missing_dependency_inputs")

        for artifact in request.subtask.expected_artifacts:
            if self._scenario == "missing_artifact" and request.subtask.subtask_id == "write_script":
                continue
            artifact_path = request.context.worktree_path / artifact.normalized
            artifact_path.parent.mkdir(parents=True, exist_ok=True)
            artifact_path.write_text(f"{request.subtask.subtask_id}\n", encoding="utf-8")

        if self._scenario == "ownership_violation" and request.subtask.subtask_id == "write_script":
            (request.context.worktree_path / "outside.txt").write_text("violation\n", encoding="utf-8")

        return SubtaskAdapterResult(ok=True)


def build_subtask(
    subtask_id: str,
    owned_path: str,
    *,
    dependencies: tuple[str, ...] = (),
    read_paths: tuple[str, ...] = ("src/",),
) -> TaskSplitSubtask:
    owned = DeclaredPath.from_raw(owned_path)
    return TaskSplitSubtask(
        subtask_id=subtask_id,
        role="worker",
        goal=f"Create {owned.render()}",
        owned_paths=(owned,),
        read_paths=tuple(DeclaredPath.from_raw(item) for item in read_paths),
        dependencies=dependencies,
        expected_artifacts=(owned,),
        acceptance=(AcceptanceCheck(text=f"{owned.render()} exists"),),
    )


def build_plan() -> TaskSplitPlan:
    return TaskSplitPlan(
        schema_version=1,
        task_id="demo_subtask_execution",
        subtasks=(
            build_subtask("write_script", "scripts/run_demo_validation.sh"),
            build_subtask(
                "write_report",
                "reports/runtime/demo_report.md",
                dependencies=("write_script",),
            ),
        ),
    )


def execute_scenario(scenario_name: str) -> dict[str, object]:
    launch_log: list[str] = []
    with tempfile.TemporaryDirectory() as temp_dir:
        root = Path(temp_dir)
        repo_path = root / "repo"
        init_repo(repo_path)

        plan = build_plan()
        plan_path = root / f"{scenario_name}.yaml"
        plan_path.write_text(dump_yaml(plan.as_mapping()), encoding="utf-8")
        loaded_plan = load_task_split_plan(plan_path)

        runner = SubtaskExecutionRunner(
            adapter=ScenarioAdapter(scenario=scenario_name, launch_log=launch_log),
        )
        result = runner.run(
            SubtaskExecutionRequest(
                repo_path=repo_path,
                base_branch="main",
                plan=loaded_plan,
                run_id=f"subtask-execution-{scenario_name}",
                output_root=root / "runs",
                artifact_root=root / "artifacts",
            )
        )
        trace = parse_yaml_mapping(result.trace_path.read_text(encoding="utf-8"))
        final_gate = parse_yaml_mapping(result.final_gate_path.read_text(encoding="utf-8"))

        payload: dict[str, object] = {
            "status": result.status,
            "launch_log": launch_log,
            "trace": trace,
            "final_gate": final_gate,
            "trace_path": str(result.trace_path),
            "results_path": str(result.results_path),
            "final_gate_path": str(result.final_gate_path),
        }
        if scenario_name == "accept_path":
            payload["copied_supervisor_artifacts"] = {
                "trace": result.trace_path.read_text(encoding="utf-8"),
                "results": result.results_path.read_text(encoding="utf-8"),
                "final_gate": result.final_gate_path.read_text(encoding="utf-8"),
            }
        return payload


scenario_results = {
    "accept_path": execute_scenario("accept_path"),
    "missing_artifact": execute_scenario("missing_artifact"),
    "ownership_violation": execute_scenario("ownership_violation"),
    "dependency_failure": execute_scenario("missing_artifact"),
}

accept_trace = scenario_results["accept_path"]["trace"]["subtask_execution_trace"]
accept_gate = scenario_results["accept_path"]["final_gate"]["final_gate"]
missing_gate = scenario_results["missing_artifact"]["final_gate"]["final_gate"]
ownership_gate = scenario_results["ownership_violation"]["final_gate"]["final_gate"]
dependency_gate = scenario_results["dependency_failure"]["final_gate"]["final_gate"]

dependency_failure_trace = scenario_results["dependency_failure"]["trace"]["subtask_execution_trace"]

checks = {
    "dependency_order_verified": accept_trace["execution_order"][0]["subtask_id"] == "write_script"
    and accept_trace["execution_order"][1]["subtask_id"] == "write_report",
    "expected_artifacts_verified": accept_gate["expected_artifacts_complete"] is True,
    "ownership_enforcement_verified": ownership_gate["status"] == "REJECT"
    and scenario_results["ownership_violation"]["trace"]["subtask_execution_trace"]["execution_order"][0]["reason"]
    == "ownership_violation",
    "failure_skip_behavior_verified": dependency_gate["status"] == "REJECT"
    and dependency_failure_trace["execution_order"][1]["status"] == "SKIPPED",
    "final_gate_written": accept_gate["status"] == "ACCEPT",
}
passed = (
    scenario_results["accept_path"]["status"] == "ACCEPT"
    and missing_gate["status"] == "REJECT"
    and ownership_gate["status"] == "REJECT"
    and dependency_gate["status"] == "REJECT"
    and all(checks.values())
)

artifact_root.mkdir(parents=True, exist_ok=True)
supervisor_root = artifact_root / "supervisor"
supervisor_root.mkdir(parents=True, exist_ok=True)
copied = scenario_results["accept_path"]["copied_supervisor_artifacts"]
(supervisor_root / "subtask_execution_trace.yaml").write_text(copied["trace"], encoding="utf-8")
(supervisor_root / "subtask_results.yaml").write_text(copied["results"], encoding="utf-8")
(supervisor_root / "final_gate.yaml").write_text(copied["final_gate"], encoding="utf-8")

summary = {
    "passed": passed,
    "task_id": "demo_subtask_execution",
    "dependency_order_verified": checks["dependency_order_verified"],
    "expected_artifacts_verified": checks["expected_artifacts_verified"],
    "ownership_enforcement_verified": checks["ownership_enforcement_verified"],
    "failure_skip_behavior_verified": checks["failure_skip_behavior_verified"],
    "final_gate_written": checks["final_gate_written"],
    "scenarios": {
        "accept_path": {
            "expected": "ACCEPT",
            "actual": scenario_results["accept_path"]["status"],
        },
        "missing_artifact": {
            "expected": "REJECT",
            "actual": scenario_results["missing_artifact"]["status"],
        },
        "ownership_violation": {
            "expected": "REJECT",
            "actual": scenario_results["ownership_violation"]["status"],
        },
        "dependency_failure": {
            "expected": "REJECT",
            "actual": scenario_results["dependency_failure"]["status"],
        },
    },
    "artifacts": [
        str((artifact_root / "supervisor" / "subtask_execution_trace.yaml").relative_to(repo_root)),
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
    "# Subtask Execution V1 Validation",
    "",
    "## Result",
    "",
    f"- passed: {str(passed).lower()}",
    f"- dependency_order_verified: {str(checks['dependency_order_verified']).lower()}",
    f"- expected_artifacts_verified: {str(checks['expected_artifacts_verified']).lower()}",
    f"- ownership_enforcement_verified: {str(checks['ownership_enforcement_verified']).lower()}",
    f"- failure_skip_behavior_verified: {str(checks['failure_skip_behavior_verified']).lower()}",
    f"- final_gate_written: {str(checks['final_gate_written']).lower()}",
    "",
    "## Command",
    "",
    "```bash",
    "scripts/run_subtask_execution_v1_validation.sh",
    "```",
    "",
    "## Scenario Matrix",
    "",
    "- accept_path: ACCEPT",
    "- missing_artifact: REJECT",
    "- ownership_violation: REJECT",
    "- dependency_failure: REJECT",
    "",
    "## Artifacts",
    "",
    f"- {(artifact_root / 'supervisor' / 'subtask_execution_trace.yaml').relative_to(repo_root)}",
    f"- {(artifact_root / 'supervisor' / 'subtask_results.yaml').relative_to(repo_root)}",
    f"- {(artifact_root / 'supervisor' / 'final_gate.yaml').relative_to(repo_root)}",
    f"- {summary_path.relative_to(repo_root)}",
    f"- {report_path.relative_to(repo_root)}",
    f"- {matrix_path.relative_to(repo_root)}",
]
report_path.parent.mkdir(parents=True, exist_ok=True)
report_path.write_text("\n".join(report_lines) + "\n", encoding="utf-8")

matrix_payload = {
    "subtask_execution_v1_validation": {
        "passed": passed,
        "dependency_order_verified": checks["dependency_order_verified"],
        "expected_artifacts_verified": checks["expected_artifacts_verified"],
        "ownership_enforcement_verified": checks["ownership_enforcement_verified"],
        "failure_skip_behavior_verified": checks["failure_skip_behavior_verified"],
        "final_gate_written": checks["final_gate_written"],
        "scenarios": {
            key: {"expected": value["expected"], "actual": value["actual"]}
            for key, value in summary["scenarios"].items()
        },
    }
}
matrix_path.write_text(dump_yaml(matrix_payload), encoding="utf-8")

if not passed:
    raise SystemExit("subtask execution validation failed")
PY
