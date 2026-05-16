from __future__ import annotations

from dataclasses import dataclass
import re
from typing import Any, Iterable, Mapping

from .planner_contract import PlannerContractReport, validate_planner_plan
from .product_request import ProductRequest


Status = str


@dataclass(frozen=True, slots=True)
class ScoreCard:
    status: Status
    reason: str

    def as_mapping(self) -> dict[str, str]:
        return {"status": self.status, "reason": self.reason}


def generate_planner_score(request: ProductRequest, plan_payload: Mapping[str, Any]) -> dict[str, Any]:
    report = validate_planner_plan(plan_payload)
    plan = _extract_plan(plan_payload)
    tasks = _extract_tasks(plan)
    commit_plan = _extract_commit_plan(plan)
    final_validation = _extract_final_validation(plan)

    goal_alignment = _score_goal_alignment(request=request, tasks=tasks)
    scope_control = _score_scope_control(request=request, tasks=tasks, commit_plan=commit_plan)
    file_boundary = _score_file_boundary(tasks=tasks, report=report)
    validation_quality = _score_validation_quality(tasks=tasks, final_validation=final_validation, report=report)
    rollback_safety = _score_rollback_safety(plan=plan, commit_plan=commit_plan, report=report)

    cards = {
        "goal_alignment": goal_alignment,
        "scope_control": scope_control,
        "file_boundary": file_boundary,
        "validation_quality": validation_quality,
        "rollback_safety": rollback_safety,
    }
    verdict, reasons = _select_verdict(cards)
    return {
        "planner_score": {
            **{name: card.as_mapping() for name, card in cards.items()},
            "verdict": verdict,
            "reasons": reasons,
        }
    }


def _score_goal_alignment(*, request: ProductRequest, tasks: list[Mapping[str, Any]]) -> ScoreCard:
    if not tasks:
        return ScoreCard("FAIL", "No implementation tasks were generated from the product request.")
    task_texts = [_task_text(task) for task in tasks]
    missing_items = [item for item in request.must_have if not _requirement_is_mapped(item, task_texts)]
    goal_tokens = _keywords(request.goal)
    mapped_goal = any(goal_tokens.intersection(_keywords(text)) for text in task_texts) if goal_tokens else True
    if missing_items or not mapped_goal:
        reason_parts = []
        if missing_items:
            reason_parts.append(f"Missing must-have coverage for: {', '.join(missing_items)}.")
        if not mapped_goal:
            reason_parts.append("The user goal is not reflected in the generated tasks.")
        return ScoreCard("FAIL", " ".join(reason_parts))
    return ScoreCard("PASS", "Every must-have item and the user goal are mapped to concrete tasks.")


def _score_scope_control(
    *,
    request: ProductRequest,
    tasks: list[Mapping[str, Any]],
    commit_plan: list[Mapping[str, Any]],
) -> ScoreCard:
    texts = [*[_task_text(task) for task in tasks], *[_commit_text(commit) for commit in commit_plan]]
    leaked_scope = [item for item in request.out_of_scope if _out_of_scope_leaks(item, texts)]
    if leaked_scope:
        return ScoreCard("FAIL", f"Out-of-scope work leaked into the plan: {', '.join(leaked_scope)}.")
    return ScoreCard("PASS", "The plan stays inside the declared product scope and constraints.")


def _score_file_boundary(*, tasks: list[Mapping[str, Any]], report: PlannerContractReport) -> ScoreCard:
    overlap_errors = [error for error in report.errors if "ownership overlaps" in error or "files_allowed" in error]
    if overlap_errors:
        return ScoreCard("FAIL", overlap_errors[0])
    if any(not task.get("files_forbidden") for task in tasks):
        return ScoreCard("WARN", "At least one task is missing an explicit forbidden-file boundary.")
    return ScoreCard("PASS", "Worker file ownership is explicit and non-overlapping.")


def _score_validation_quality(
    *,
    tasks: list[Mapping[str, Any]],
    final_validation: Mapping[str, Any],
    report: PlannerContractReport,
) -> ScoreCard:
    report_text = " ".join(report.errors)
    if "git status --short" not in final_validation.get("commands", []):
        return ScoreCard("FAIL", "Final validation is missing 'git status --short'.")
    if not any(_contains_test_command(task.get("validation", {}).get("commands", [])) for task in tasks):
        return ScoreCard("FAIL", "No task includes an automated test command.")
    if "yes/no checkable" in report_text:
        return ScoreCard("FAIL", "One or more success conditions are not yes/no checkable.")
    if not any("build" in command for command in final_validation.get("commands", [])):
        return ScoreCard("WARN", "Final validation does not include a build command.")
    return ScoreCard("PASS", "Validation commands are concrete, testable, and contract-complete.")


def _score_rollback_safety(
    *,
    plan: Mapping[str, Any],
    commit_plan: list[Mapping[str, Any]],
    report: PlannerContractReport,
) -> ScoreCard:
    if any("message must be specific" in error for error in report.errors):
        return ScoreCard("FAIL", "Commit messages are too vague for safe rollback review.")
    branch = plan.get("implementation_plan", {}).get("branch", {})
    if not branch.get("name") or not branch.get("reason"):
        return ScoreCard("FAIL", "The branch strategy is incomplete.")
    if not commit_plan:
        return ScoreCard("FAIL", "The plan does not include a commit-by-commit rollback surface.")
    if not any("rollback" in _commit_text(commit).lower() for commit in commit_plan) and not any(
        "rollback" in reason.lower() for reason in plan.get("interpretation", {}).get("risks", [])
    ):
        return ScoreCard("WARN", "Rollback guidance is implicit instead of explicit.")
    return ScoreCard("PASS", "The plan has a bounded branch strategy and reviewable commit slices.")


def _select_verdict(cards: Mapping[str, ScoreCard]) -> tuple[str, list[str]]:
    fail_reasons = [f"{name}: {card.reason}" for name, card in cards.items() if card.status == "FAIL"]
    warn_reasons = [f"{name}: {card.reason}" for name, card in cards.items() if card.status == "WARN"]
    if fail_reasons:
        return "REJECT", fail_reasons
    if len(warn_reasons) <= 1:
        return "ACCEPT", warn_reasons or ["The planner contract is valid and review-ready."]
    if len(warn_reasons) <= 2:
        return "REVISE", warn_reasons
    return "REJECT", warn_reasons


def _extract_plan(plan_payload: Mapping[str, Any]) -> Mapping[str, Any]:
    plan = plan_payload.get("planner_plan")
    return plan if isinstance(plan, Mapping) else {}


def _extract_tasks(plan: Mapping[str, Any]) -> list[Mapping[str, Any]]:
    implementation_plan = plan.get("implementation_plan")
    if not isinstance(implementation_plan, Mapping):
        return []
    tasks = implementation_plan.get("tasks")
    return [item for item in tasks if isinstance(item, Mapping)] if isinstance(tasks, list) else []


def _extract_commit_plan(plan: Mapping[str, Any]) -> list[Mapping[str, Any]]:
    commit_plan = plan.get("commit_plan")
    return [item for item in commit_plan if isinstance(item, Mapping)] if isinstance(commit_plan, list) else []


def _extract_final_validation(plan: Mapping[str, Any]) -> Mapping[str, Any]:
    final_validation = plan.get("final_validation")
    return final_validation if isinstance(final_validation, Mapping) else {}


def _task_text(task: Mapping[str, Any]) -> str:
    validation = task.get("validation")
    validation_commands = validation.get("commands", []) if isinstance(validation, Mapping) else []
    return " ".join(
        [
            str(task.get("id", "")),
            str(task.get("owner", "")),
            str(task.get("purpose", "")),
            *[str(item) for item in task.get("deliverables", []) if isinstance(item, str)],
            *[str(item) for item in validation_commands if isinstance(item, str)],
        ]
    )


def _commit_text(commit: Mapping[str, Any]) -> str:
    return " ".join(
        [
            str(commit.get("message", "")),
            str(commit.get("why", "")),
            *[str(item) for item in commit.get("changes", []) if isinstance(item, str)],
            *[str(item) for item in commit.get("impact", []) if isinstance(item, str)],
        ]
    )


def _requirement_is_mapped(requirement: str, task_texts: Iterable[str]) -> bool:
    requirement_tokens = _keywords(requirement)
    if not requirement_tokens:
        return True
    for task_text in task_texts:
        if requirement_tokens.intersection(_keywords(task_text)):
            return True
    return False


def _contains_test_command(commands: Iterable[Any]) -> bool:
    return any(isinstance(command, str) and "test" in command.lower() for command in commands)


def _out_of_scope_leaks(requirement: str, texts: Iterable[str]) -> bool:
    requirement_tokens = _keywords(requirement)
    if not requirement_tokens:
        return False
    required_matches = len(requirement_tokens) if len(requirement_tokens) <= 2 else max(2, len(requirement_tokens) - 1)
    for text in texts:
        if len(requirement_tokens.intersection(_keywords(text))) >= required_matches:
            return True
    return False


def _keywords(text: str) -> set[str]:
    stop_words = {"the", "and", "for", "with", "that", "this", "into", "from", "user", "task", "basic"}
    tokens = {token for token in re.findall(r"[a-z0-9]+", text.lower()) if len(token) > 2}
    normalized = {token for token in tokens if token not in stop_words}
    singularized = {token[:-1] for token in normalized if token.endswith("s") and len(token) > 3}
    return normalized.union(singularized)
