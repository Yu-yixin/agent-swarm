#!/usr/bin/env bash
set -euo pipefail

repo_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$repo_root"
export PYTHONPATH="$repo_root/src"

summary_path="$repo_root/.swarm-runs/task-splitting-v1-validation/task_splitting_summary.json"
report_path="$repo_root/reports/runtime/task_splitting_v1_report.md"
matrix_path="$repo_root/reports/runtime/task_splitting_v1_matrix.yaml"
fixture_path="$repo_root/tests/fixtures/task_splitting/runtime_task_splitting_demo.yaml"

echo "repo_root=$repo_root"
echo "fixture=$fixture_path"

status_before="$(git -C "$repo_root" status --short --untracked-files=all)"
if [[ -n "$status_before" ]]; then
  echo "git status must be clean before task splitting validation" >&2
  printf '%s\n' "$status_before" >&2
  exit 1
fi

rm -rf "$repo_root/.swarm-runs/task-splitting-v1-validation"

python3 - "$repo_root" "$fixture_path" "$summary_path" "$report_path" "$matrix_path" <<'PY'
from __future__ import annotations

import json
import subprocess
import tempfile
from pathlib import Path
import sys

from swarm_orchestrator.contracts import AcceptanceCheck, DeclaredPath, TaskSplitPlan, TaskSplitSubtask
from swarm_orchestrator.runtime import (
    TaskSplitPlanner,
    TaskSplitValidationError,
    TaskSplitValidator,
    dump_yaml,
    load_task_split_input,
)
from tests.runtime_test_support import init_repo


repo_root = Path(sys.argv[1])
fixture_path = Path(sys.argv[2])
summary_path = Path(sys.argv[3])
report_path = Path(sys.argv[4])
matrix_path = Path(sys.argv[5])


def build_subtask(
    subtask_id: str,
    owned_path: str,
    *,
    dependencies: tuple[str, ...] = (),
    expected_artifact: str | None = None,
) -> TaskSplitSubtask:
    owned = DeclaredPath.from_raw(owned_path)
    artifact = DeclaredPath.from_raw(expected_artifact) if expected_artifact is not None else owned
    return TaskSplitSubtask(
        subtask_id=subtask_id,
        role="worker",
        goal=f"Create {owned.render()}",
        owned_paths=(owned,),
        read_paths=(),
        dependencies=dependencies,
        expected_artifacts=(artifact,),
        acceptance=(AcceptanceCheck(text=f"{owned.render()} exists"),),
    )


planner = TaskSplitPlanner()
validator = TaskSplitValidator()

with tempfile.TemporaryDirectory() as temp_dir:
    workspace = Path(temp_dir)
    scenario_repo = workspace / "scenario-repo"
    init_repo(scenario_repo)
    output_a = workspace / "plan-a.yaml"
    output_b = workspace / "plan-b.yaml"

    subprocess.run(
        [
            "python3",
            "-m",
            "swarm_orchestrator.cli",
            "task-split-plan",
            "--input",
            str(fixture_path),
            "--output",
            str(output_a),
        ],
        check=True,
        cwd=repo_root,
    )
    subprocess.run(
        [
            "python3",
            "-m",
            "swarm_orchestrator.cli",
            "task-split-plan",
            "--input",
            str(fixture_path),
            "--output",
            str(output_b),
        ],
        check=True,
        cwd=repo_root,
    )

    first_bytes = output_a.read_bytes()
    second_bytes = output_b.read_bytes()
    if first_bytes != second_bytes:
        raise SystemExit("deterministic split output mismatch")

    task_input = load_task_split_input(fixture_path)
    plan = planner.plan(task_input)
    validated = validator.validate(task_input=task_input, plan=plan)

    invalid_cases = {
        "duplicate_owned_file": TaskSplitPlan(
            schema_version=1,
            task_id=task_input.task.task_id,
            subtasks=(
                build_subtask("write_one", "scripts/run_demo_validation.sh"),
                build_subtask("write_two", "scripts/run_demo_validation.sh"),
            ),
        ),
        "parent_child_ownership_conflict": TaskSplitPlan(
            schema_version=1,
            task_id=task_input.task.task_id,
            subtasks=(
                build_subtask("write_scripts_dir", "scripts/"),
                build_subtask("write_script_file", "scripts/run_demo_validation.sh"),
            ),
        ),
        "missing_dependency": TaskSplitPlan(
            schema_version=1,
            task_id=task_input.task.task_id,
            subtasks=(build_subtask("write_script", "scripts/run_demo_validation.sh", dependencies=("missing",)),),
        ),
        "dependency_cycle": TaskSplitPlan(
            schema_version=1,
            task_id=task_input.task.task_id,
            subtasks=(
                build_subtask("write_script", "scripts/run_demo_validation.sh", dependencies=("write_report",)),
                build_subtask(
                    "write_report",
                    "reports/runtime/demo_validation_report.md",
                    dependencies=("write_script",),
                ),
            ),
        ),
        "artifact_outside_owned_paths": TaskSplitPlan(
            schema_version=1,
            task_id=task_input.task.task_id,
            subtasks=(
                build_subtask(
                    "write_script",
                    "scripts/run_demo_validation.sh",
                    expected_artifact="reports/runtime/demo_validation_report.md",
                ),
            ),
        ),
        "owned_path_outside_allowed_paths": TaskSplitPlan(
            schema_version=1,
            task_id=task_input.task.task_id,
            subtasks=(build_subtask("write_docs", "docs/task_split.md"),),
        ),
    }
    expected_codes = {
        "duplicate_owned_file": "OWNERSHIP_CONFLICT",
        "parent_child_ownership_conflict": "OWNERSHIP_CONFLICT",
        "missing_dependency": "MISSING_DEPENDENCY",
        "dependency_cycle": "DEPENDENCY_CYCLE_DETECTED",
        "artifact_outside_owned_paths": "ARTIFACT_OUTSIDE_OWNED_PATHS",
        "owned_path_outside_allowed_paths": "OWNED_PATH_OUTSIDE_ALLOWED_PATHS",
    }

    conflict_results = {}
    for case_name, invalid_plan in invalid_cases.items():
        try:
            validator.validate(task_input=task_input, plan=invalid_plan)
        except TaskSplitValidationError as error:
            if error.code != expected_codes[case_name]:
                raise SystemExit(f"{case_name} raised {error.code}, expected {expected_codes[case_name]}")
            conflict_results[case_name] = {"accepted": False, "code": error.code}
        else:
            raise SystemExit(f"{case_name} was accepted unexpectedly")

summary = {
    "task_id": task_input.task.task_id,
    "schema_version": plan.schema_version,
    "deterministic_output_verified": True,
    "conflict_detection_verified": True,
    "dependency_cycle_detection_verified": True,
    "artifact_ownership_verified": True,
    "topological_order": list(validated.topological_order),
    "subtask_ids": list(validated.subtask_ids),
    "artifacts": [
        str(summary_path.relative_to(repo_root)),
        str(report_path.relative_to(repo_root)),
        str(matrix_path.relative_to(repo_root)),
    ],
    "conflict_results": conflict_results,
}
summary_path.parent.mkdir(parents=True, exist_ok=True)
summary_path.write_text(json.dumps(summary, indent=2, sort_keys=True) + "\n", encoding="utf-8")

report_lines = [
    "# Task Splitting V1 Validation",
    "",
    "## Result",
    "",
    "- passed: true",
    "- deterministic_output_verified: true",
    "- conflict_detection_verified: true",
    "- dependency_cycle_detection_verified: true",
    "- artifact_ownership_verified: true",
    "",
    "## Command",
    "",
    "```bash",
    "scripts/run_task_splitting_v1_validation.sh",
    "```",
    "",
    "## Topological Order",
    "",
    f"- {' -> '.join(validated.topological_order)}",
    "",
    "## Artifacts",
    "",
    f"- {summary_path.relative_to(repo_root)}",
    f"- {report_path.relative_to(repo_root)}",
    f"- {matrix_path.relative_to(repo_root)}",
    "",
    "## Git Status",
    "",
    "- clean",
]
report_path.parent.mkdir(parents=True, exist_ok=True)
report_path.write_text("\n".join(report_lines) + "\n", encoding="utf-8")

matrix_payload = {
    "task_splitting_v1_validation": {
        "fixture": str(fixture_path.relative_to(repo_root)),
        "passed": True,
        "deterministic_output_verified": True,
        "conflict_detection_verified": True,
        "dependency_cycle_detection_verified": True,
        "artifact_ownership_verified": True,
        "subtasks": [subtask.as_mapping() for subtask in plan.subtasks],
        "topological_order": list(validated.topological_order),
        "conflict_results": conflict_results,
    }
}
matrix_path.write_text(dump_yaml(matrix_payload), encoding="utf-8")
PY

status_after="$(git -C "$repo_root" status --short --untracked-files=all)"
printf '%s\n' "$status_after"
if [[ -n "$status_after" ]]; then
  echo "task splitting validation left the repo dirty" >&2
  exit 1
fi
