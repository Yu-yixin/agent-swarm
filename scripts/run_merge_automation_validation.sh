#!/usr/bin/env bash
set -euo pipefail

repo_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$repo_root"
export PYTHONPATH="$repo_root/src"

current_branch="$(git branch --show-current)"
output_root="$repo_root/.swarm-runs/merge-automation-validation"
matrix_path="$repo_root/reports/runtime/merge_automation_matrix.yaml"
report_path="$repo_root/reports/runtime/merge_automation_report.md"
summary_path="$output_root/merge_automation_summary.json"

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
  tests.test_merge_automation \
  tests.test_runtime_freeze \
  tests.test_final_gate_dag_validation \
  tests.test_supervisor_digest_only_gate \
  -v

echo "== merge automation scenarios =="
python3 - <<'PY' "$output_root" "$summary_path"
from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path

from swarm_orchestrator.runtime import (
    MergeAutomationController,
    WorkerSummary,
)

from tests.runtime_test_support import init_repo


output_root = Path(sys.argv[1]).resolve()
summary_path = Path(sys.argv[2]).resolve()


def git(repo_path: Path, *args: str) -> str:
    result = subprocess.run(
        ["git", "-C", repo_path, *args],
        check=True,
        capture_output=True,
        text=True,
    )
    return result.stdout.strip()


def init_validation_repo(name: str) -> Path:
    repo_path = output_root / name / "repo"
    if repo_path.parent.exists():
        shutil.rmtree(repo_path.parent)
    init_repo(repo_path)
    exclude_path = repo_path / ".git" / "info" / "exclude"
    lines = exclude_path.read_text(encoding="utf-8").splitlines()
    if ".artifacts/" not in lines:
        exclude_path.write_text("\n".join(lines + [".artifacts/"]).lstrip("\n") + "\n", encoding="utf-8")
    return repo_path


def create_worker_branch_commit(
    *,
    repo_path: Path,
    branch_name: str,
    filename: str,
    contents: str,
    message: str,
    from_ref: str = "main",
) -> tuple[str, int]:
    subprocess.run(["git", "-C", repo_path, "checkout", "-b", branch_name, from_ref], check=True, capture_output=True, text=True)
    target = repo_path / filename
    target.write_text(contents, encoding="utf-8")
    subprocess.run(["git", "-C", repo_path, "add", filename], check=True, capture_output=True, text=True)
    subprocess.run(["git", "-C", repo_path, "commit", "-m", message], check=True, capture_output=True, text=True)
    commit_sha = git(repo_path, "rev-parse", "HEAD")
    commit_count = int(git(repo_path, "rev-list", "--count", f"{from_ref}..HEAD"))
    subprocess.run(["git", "-C", repo_path, "checkout", "main"], check=True, capture_output=True, text=True)
    return commit_sha, commit_count


def create_readme_change_branch(
    *,
    repo_path: Path,
    branch_name: str,
    replacement: str,
    message: str,
    from_ref: str = "main",
) -> tuple[str, int]:
    subprocess.run(["git", "-C", repo_path, "checkout", "-b", branch_name, from_ref], check=True, capture_output=True, text=True)
    readme = repo_path / "README.md"
    readme.write_text(replacement + "\n", encoding="utf-8")
    subprocess.run(["git", "-C", repo_path, "add", "README.md"], check=True, capture_output=True, text=True)
    subprocess.run(["git", "-C", repo_path, "commit", "-m", message], check=True, capture_output=True, text=True)
    commit_sha = git(repo_path, "rev-parse", "HEAD")
    commit_count = int(git(repo_path, "rev-list", "--count", f"{from_ref}..HEAD"))
    subprocess.run(["git", "-C", repo_path, "checkout", "main"], check=True, capture_output=True, text=True)
    return commit_sha, commit_count


def write_validation_report(path: Path, *, ok: bool = True) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"ok": ok}, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def make_summary(
    *,
    artifact_root: Path,
    worker_id: str,
    branch_name: str,
    commit_sha: str | None,
    commit_count: int | None,
    validation_exists: bool = True,
    validation_ok: bool = True,
    status: str = "success",
) -> WorkerSummary:
    worker_dir = artifact_root / "workers" / worker_id
    worker_dir.mkdir(parents=True, exist_ok=True)
    artifact_path = worker_dir / "agent_result.yaml"
    artifact_path.write_text(
        "\n".join(
            (
                "status: success",
                f"worker_id: {worker_id}",
                f"task_id: {worker_id.lower()}",
                f"commit_sha: {commit_sha or 'none'}",
                "summary: synthetic merge validation artifact",
                "artifacts:",
                "  - agent_result.yaml",
                "",
            )
        ),
        encoding="utf-8",
    )
    validation_report_path = worker_dir / "worker-result.json"
    if validation_exists:
        write_validation_report(validation_report_path, ok=validation_ok)
    return WorkerSummary(
        passed=status == "success",
        status=status,
        artifact="agent_result.yaml",
        artifact_path=artifact_path,
        codex_exit_code=0,
        container_exit_code=0,
        worker_branch=branch_name,
        failure_code=None,
        failure_reason=None,
        validation_report_path=validation_report_path,
        worker_commit_count=commit_count,
        collected_artifacts={},
        artifact_bus_dir=None,
        worker_head_sha=commit_sha,
        dependency_input_dir=None,
        depends_on=(),
        worker_state="SUCCESS_TRUSTED" if status == "success" else "FAILED_UNTRUSTED",
        artifact_trust_state="TRUSTED" if status == "success" else "UNTRUSTED",
        reused_from_run_id=None,
    )


def evaluate_merge(
    *,
    repo_path: Path,
    run_id: str,
    worker_order: tuple[str, ...],
    worker_summaries: dict[str, WorkerSummary],
    auto_merge_enabled: bool = True,
) -> tuple[dict[str, object], dict[str, object]]:
    controller = MergeAutomationController()
    artifact_root = repo_path / ".artifacts" / run_id
    (artifact_root / "supervisor").mkdir(parents=True, exist_ok=True)
    frozen_base_ref = git(repo_path, "rev-parse", "main")
    evaluation = controller.generate_merge_gate(
        run_id=run_id,
        repo_path=repo_path,
        artifact_root=artifact_root,
        base_branch="main",
        frozen_base_ref=frozen_base_ref,
        worker_order=worker_order,
        worker_summaries=worker_summaries,
        replay_source_run_id=None,
        auto_merge_enabled=auto_merge_enabled,
    )
    result = controller.execute_auto_merge(
        repo_path=repo_path,
        base_branch="main",
        evaluation=evaluation,
        auto_merge_enabled=auto_merge_enabled,
    )
    return evaluation.payload, result


accept_repo = init_validation_repo("accept")
accept_before_sha = git(accept_repo, "rev-parse", "main")
accept_commit_sha, accept_commit_count = create_worker_branch_commit(
    repo_path=accept_repo,
    branch_name="worker/W01-accept",
    filename="accept.txt",
    contents="accept\n",
    message="accept change",
)
accept_gate, accept_result = evaluate_merge(
    repo_path=accept_repo,
    run_id="accept_run",
    worker_order=("W01",),
    worker_summaries={
        "W01": make_summary(
            artifact_root=accept_repo / ".artifacts" / "accept_run",
            worker_id="W01",
            branch_name="worker/W01-accept",
            commit_sha=accept_commit_sha,
            commit_count=accept_commit_count,
        )
    },
)
accept_after_sha = git(accept_repo, "rev-parse", "main")

reject_repo = init_validation_repo("reject")
reject_before_sha = git(reject_repo, "rev-parse", "main")
reject_commit_sha, reject_commit_count = create_worker_branch_commit(
    repo_path=reject_repo,
    branch_name="worker/W01-reject",
    filename="reject.txt",
    contents="reject\n",
    message="reject change",
)
reject_gate, reject_result = evaluate_merge(
    repo_path=reject_repo,
    run_id="reject_run",
    worker_order=("W01",),
    worker_summaries={
        "W01": make_summary(
            artifact_root=reject_repo / ".artifacts" / "reject_run",
            worker_id="W01",
            branch_name="worker/W01-reject",
            commit_sha=reject_commit_sha,
            commit_count=reject_commit_count,
            validation_exists=False,
        )
    },
)
reject_after_sha = git(reject_repo, "rev-parse", "main")

needs_review_repo = init_validation_repo("needs-review")
needs_review_before_sha = git(needs_review_repo, "rev-parse", "main")
needs_review_commit_sha, needs_review_commit_count = create_worker_branch_commit(
    repo_path=needs_review_repo,
    branch_name="worker/W01-needs-review",
    filename="needs_review_1.txt",
    contents="needs review one\n",
    message="needs review change one",
)
subprocess.run(["git", "-C", needs_review_repo, "checkout", "worker/W01-needs-review"], check=True, capture_output=True, text=True)
(needs_review_repo / "needs_review_2.txt").write_text("needs review two\n", encoding="utf-8")
subprocess.run(["git", "-C", needs_review_repo, "add", "needs_review_2.txt"], check=True, capture_output=True, text=True)
subprocess.run(
    ["git", "-C", needs_review_repo, "commit", "-m", "needs review change two"],
    check=True,
    capture_output=True,
    text=True,
)
needs_review_commit_sha = git(needs_review_repo, "rev-parse", "HEAD")
needs_review_commit_count = int(git(needs_review_repo, "rev-list", "--count", "main..HEAD"))
subprocess.run(["git", "-C", needs_review_repo, "checkout", "main"], check=True, capture_output=True, text=True)
needs_review_gate, needs_review_result = evaluate_merge(
    repo_path=needs_review_repo,
    run_id="needs_review_run",
    worker_order=("W01",),
    worker_summaries={
        "W01": make_summary(
            artifact_root=needs_review_repo / ".artifacts" / "needs_review_run",
            worker_id="W01",
            branch_name="worker/W01-needs-review",
            commit_sha=needs_review_commit_sha,
            commit_count=needs_review_commit_count,
        )
    },
)
needs_review_after_sha = git(needs_review_repo, "rev-parse", "main")

dirty_repo = init_validation_repo("dirty")
dirty_before_sha = git(dirty_repo, "rev-parse", "main")
dirty_commit_sha, dirty_commit_count = create_worker_branch_commit(
    repo_path=dirty_repo,
    branch_name="worker/W01-dirty",
    filename="dirty.txt",
    contents="dirty\n",
    message="dirty change",
)
(dirty_repo / "README.md").write_text("hello\ndirty working tree\n", encoding="utf-8")
dirty_gate, dirty_result = evaluate_merge(
    repo_path=dirty_repo,
    run_id="dirty_run",
    worker_order=("W01",),
    worker_summaries={
        "W01": make_summary(
            artifact_root=dirty_repo / ".artifacts" / "dirty_run",
            worker_id="W01",
            branch_name="worker/W01-dirty",
            commit_sha=dirty_commit_sha,
            commit_count=dirty_commit_count,
        )
    },
)
dirty_after_sha = git(dirty_repo, "rev-parse", "main")

conflict_repo = init_validation_repo("conflict")
conflict_before_sha = git(conflict_repo, "rev-parse", "main")
conflict_commit_one_sha, conflict_commit_one_count = create_readme_change_branch(
    repo_path=conflict_repo,
    branch_name="worker/W01-conflict",
    replacement="worker one conflict",
    message="conflict change one",
)
conflict_commit_two_sha, conflict_commit_two_count = create_readme_change_branch(
    repo_path=conflict_repo,
    branch_name="worker/W02-conflict",
    replacement="worker two conflict",
    message="conflict change two",
)
conflict_gate, conflict_result = evaluate_merge(
    repo_path=conflict_repo,
    run_id="conflict_run",
    worker_order=("W01", "W02"),
    worker_summaries={
        "W01": make_summary(
            artifact_root=conflict_repo / ".artifacts" / "conflict_run",
            worker_id="W01",
            branch_name="worker/W01-conflict",
            commit_sha=conflict_commit_one_sha,
            commit_count=conflict_commit_one_count,
        ),
        "W02": make_summary(
            artifact_root=conflict_repo / ".artifacts" / "conflict_run",
            worker_id="W02",
            branch_name="worker/W02-conflict",
            commit_sha=conflict_commit_two_sha,
            commit_count=conflict_commit_two_count,
        ),
    },
)
conflict_after_sha = git(conflict_repo, "rev-parse", "main")

summary = {
    "scenario_results": {
        "accept_branch_applies": (
            accept_gate["ready"] is True
            and accept_gate["auto_merge_safe"] is True
            and accept_result["status"] == "applied"
            and accept_before_sha != accept_after_sha
        ),
        "reject_branch_not_merged": (
            reject_gate["ready"] is False
            and reject_result["status"] == "blocked"
            and reject_before_sha == reject_after_sha
        ),
        "needs_review_branch_not_merged": (
            needs_review_gate["ready"] is True
            and needs_review_gate["auto_merge_safe"] is False
            and needs_review_result["status"] == "blocked"
            and needs_review_before_sha == needs_review_after_sha
        ),
        "dirty_repo_blocks_merge": (
            dirty_gate["auto_merge_safe"] is False
            and dirty_result["status"] == "blocked"
            and dirty_before_sha == dirty_after_sha
        ),
        "conflict_blocks_merge": (
            conflict_result["status"] == "failed"
            and conflict_before_sha == conflict_after_sha
        ),
        "missing_validation_artifact_blocks_merge": (
            any(item["code"] == "MERGE_VALIDATION_REPORT_MISSING" for item in reject_gate["blockers"])
            and reject_result["status"] == "blocked"
        ),
    },
    "required_outputs": {
        "merge_gate.yaml": str((accept_repo / ".artifacts" / "accept_run" / "supervisor" / "merge_gate.yaml").resolve()),
        "auto_merge_result.yaml": str((accept_repo / ".artifacts" / "accept_run" / "supervisor" / "auto_merge_result.yaml").resolve()),
        "merge_automation_report.md": str((Path.cwd() / "reports" / "runtime" / "merge_automation_report.md").resolve()),
        "merge_automation_matrix.yaml": str((Path.cwd() / "reports" / "runtime" / "merge_automation_matrix.yaml").resolve()),
    },
    "evidence": {
        "accept_before_sha": accept_before_sha,
        "accept_after_sha": accept_after_sha,
        "reject_before_sha": reject_before_sha,
        "reject_after_sha": reject_after_sha,
        "needs_review_before_sha": needs_review_before_sha,
        "needs_review_after_sha": needs_review_after_sha,
        "conflict_before_sha": conflict_before_sha,
        "conflict_after_sha": conflict_after_sha,
        "dirty_blockers": dirty_result["blockers"],
        "conflict_blockers": conflict_result["blockers"],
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
    "accept_branch_applies",
    "reject_branch_not_merged",
    "needs_review_branch_not_merged",
    "dirty_repo_blocks_merge",
    "conflict_blocks_merge",
    "missing_validation_artifact_blocks_merge",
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
    "# Merge Automation Report",
    "",
    f"- Branch: `{current_branch}`",
    "- Scope: `merge gate v1 + restricted auto-merge v0`",
    "",
    "## Commands",
    "",
    "- `PYTHONPATH=src python3 -m unittest tests.test_merge_automation tests.test_runtime_freeze tests.test_final_gate_dag_validation tests.test_supervisor_digest_only_gate -v`",
    "- `scripts/run_merge_automation_validation.sh`",
    "",
    "## Scenario Matrix",
    "",
    *[f"- `{name}`: `{'pass' if observed else 'fail'}`" for name, observed in scenarios.items()],
    "",
    "## Required Outputs",
    "",
    f"- `reports/runtime/merge_automation_report.md`",
    f"- `reports/runtime/merge_automation_matrix.yaml`",
    f"- `{Path(summary['required_outputs']['merge_gate.yaml']).relative_to(repo_root) if Path(summary['required_outputs']['merge_gate.yaml']).is_relative_to(repo_root) else summary['required_outputs']['merge_gate.yaml']}`",
    f"- `{Path(summary['required_outputs']['auto_merge_result.yaml']).relative_to(repo_root) if Path(summary['required_outputs']['auto_merge_result.yaml']).is_relative_to(repo_root) else summary['required_outputs']['auto_merge_result.yaml']}`",
    "",
    "## Evidence",
    "",
    "- `accept_branch_applies`: base branch fast-forwarded only for ACCEPT.",
    "- `reject_branch_not_merged`: missing validation artifact keeps REJECT branch out of base.",
    "- `needs_review_branch_not_merged`: multi-commit worker requires manual review and is not auto-merged.",
    "- `dirty_repo_blocks_merge`: dirty worktree blocks restricted auto-merge.",
    "- `conflict_blocks_merge`: conflict path fails loudly and preserves the original base ref.",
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
  echo "merge automation validation left the repo dirty" >&2
  exit 1
fi
