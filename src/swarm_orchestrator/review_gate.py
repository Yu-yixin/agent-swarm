from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, UTC
from pathlib import Path
import subprocess

from .planner_contract import validate_planner_plan, generate_planner_plan
from .planner_score import generate_planner_score
from .product_request import ProductRequest, load_product_request
from .runtime.yamlish import dump_yaml


@dataclass(frozen=True, slots=True)
class DryRunPlannerResult:
    run_id: str
    run_root: Path
    planner_plan_path: Path
    planner_score_path: Path
    review_required_path: Path
    verdict: str
    workers_started: bool


def run_dry_run_planner(
    *,
    request_path: Path,
    repo_path: Path,
    output_root: Path,
    run_id: str | None = None,
) -> DryRunPlannerResult:
    request = load_product_request(request_path)
    resolved_run_id = run_id or _default_run_id(request)
    run_root = output_root / resolved_run_id
    if run_root.exists() and any(run_root.iterdir()):
        raise ValueError(f"Run artifact directory already exists and is not empty: {run_root}")
    run_root.mkdir(parents=True, exist_ok=True)

    branch_name = _planner_branch_name(request=request, repo_path=repo_path)
    plan_payload = generate_planner_plan(request, branch_name=branch_name)
    validate_planner_plan(plan_payload).raise_for_errors()
    score_payload = generate_planner_score(request, plan_payload)
    review_payload = build_review_required(request=request, verdict=score_payload["planner_score"]["verdict"])

    planner_plan_path = run_root / "planner_plan.yaml"
    planner_score_path = run_root / "planner_score.yaml"
    review_required_path = run_root / "review_required.yaml"
    planner_plan_path.write_text(dump_yaml(plan_payload), encoding="utf-8")
    planner_score_path.write_text(dump_yaml(score_payload), encoding="utf-8")
    review_required_path.write_text(dump_yaml(review_payload), encoding="utf-8")

    return DryRunPlannerResult(
        run_id=resolved_run_id,
        run_root=run_root,
        planner_plan_path=planner_plan_path,
        planner_score_path=planner_score_path,
        review_required_path=review_required_path,
        verdict=score_payload["planner_score"]["verdict"],
        workers_started=False,
    )


def build_review_required(*, request: ProductRequest, verdict: str) -> dict[str, object]:
    return {
        "review_required": {
            "status": "WAITING_FOR_HUMAN",
            "required_decision": ["ACCEPT", "REVISE", "REJECT"],
            "review_points": [
                "goal understood correctly",
                "scope not inflated",
                "worker boundaries clear",
                "validation is yes/no",
                "rollback path exists",
            ],
            "context": {
                "request_title": request.title,
                "planner_verdict": verdict,
            },
        }
    }


def _planner_branch_name(*, request: ProductRequest, repo_path: Path) -> str:
    current_branch = _git_current_branch(repo_path)
    if current_branch and current_branch != "HEAD":
        return f"{current_branch}/{request.slug}"
    return f"plan/{request.slug}"


def _git_current_branch(repo_path: Path) -> str:
    result = subprocess.run(
        ["git", "branch", "--show-current"],
        cwd=repo_path,
        check=False,
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        return ""
    return result.stdout.strip()


def _default_run_id(request: ProductRequest) -> str:
    stamp = datetime.now(UTC).strftime("%Y%m%d%H%M%S")
    return f"planner-{stamp}-{request.slug}"
