from __future__ import annotations

from dataclasses import dataclass
from pathlib import PurePosixPath
import re
from typing import Any, Iterable, Mapping

from .product_request import ProductRequest


class PlannerContractError(ValueError):
    """Raised when a planner plan does not satisfy the contract."""


@dataclass(frozen=True, slots=True)
class PlannerContractReport:
    valid: bool
    errors: tuple[str, ...]

    def raise_for_errors(self) -> None:
        if self.errors:
            raise PlannerContractError("; ".join(self.errors))


def generate_planner_plan(request: ProductRequest, *, branch_name: str) -> dict[str, Any]:
    task_specs = _build_task_specs(request)
    files_allowed_index = [tuple(item["files_allowed"]) for item in task_specs]
    tasks: list[dict[str, Any]] = []
    for index, spec in enumerate(task_specs):
        peer_boundaries = [
            file_path
            for peer_index, peer_files in enumerate(files_allowed_index)
            if peer_index != index
            for file_path in peer_files
            if not _is_test_path(file_path)
        ]
        task = {
            "id": spec["id"],
            "owner": spec["owner"],
            "purpose": spec["purpose"],
            "files_allowed": spec["files_allowed"],
            "files_forbidden": _dedupe_list(peer_boundaries),
            "deliverables": spec["deliverables"],
            "validation": {
                "commands": spec["validation_commands"],
                "success_conditions": spec["success_conditions"],
                "failure_conditions": spec["failure_conditions"],
            },
        }
        tasks.append(task)

    final_validation_commands = _dedupe_list([*request.validation.commands, "git status --short"])
    final_success_conditions = _dedupe_list(
        [*request.validation.success_conditions, "git status --short produces no output"]
    )

    plan = {
        "planner_plan": {
            "interpretation": {
                "user_goal": request.goal,
                "assumptions": _build_assumptions(request),
                "risks": _build_risks(request),
            },
            "implementation_plan": {
                "branch": {
                    "name": branch_name,
                    "reason": f"Isolate the smallest reviewable implementation for {request.title}.",
                },
                "tasks": tasks,
            },
            "commit_plan": _build_commit_plan(task_specs),
            "final_validation": {
                "commands": final_validation_commands,
                "success_conditions": final_success_conditions,
            },
        }
    }
    return plan


def validate_planner_plan(payload: Mapping[str, Any]) -> PlannerContractReport:
    errors: list[str] = []
    plan = payload.get("planner_plan")
    if not isinstance(plan, Mapping):
        return PlannerContractReport(valid=False, errors=("planner_plan must be a mapping.",))

    interpretation = _require_mapping(plan, "interpretation", "planner_plan", errors)
    implementation_plan = _require_mapping(plan, "implementation_plan", "planner_plan", errors)
    final_validation = _require_mapping(plan, "final_validation", "planner_plan", errors)

    _require_non_empty_string(interpretation, "user_goal", "planner_plan.interpretation", errors)
    _require_string_list(interpretation, "assumptions", "planner_plan.interpretation", errors, allow_empty=False)
    _require_string_list(interpretation, "risks", "planner_plan.interpretation", errors, allow_empty=False)

    branch = _require_mapping(implementation_plan, "branch", "planner_plan.implementation_plan", errors)
    _require_non_empty_string(branch, "name", "planner_plan.implementation_plan.branch", errors)
    _require_non_empty_string(branch, "reason", "planner_plan.implementation_plan.branch", errors)
    tasks = _require_mapping_list(implementation_plan, "tasks", "planner_plan.implementation_plan", errors)

    ownerships: list[tuple[str, str]] = []
    for index, task in enumerate(tasks):
        task_source = f"planner_plan.implementation_plan.tasks[{index}]"
        _require_non_empty_string(task, "id", task_source, errors)
        _require_non_empty_string(task, "owner", task_source, errors)
        _require_non_empty_string(task, "purpose", task_source, errors)
        files_allowed = _require_string_list(task, "files_allowed", task_source, errors, allow_empty=False)
        _require_string_list(task, "files_forbidden", task_source, errors, allow_empty=True)
        _require_string_list(task, "deliverables", task_source, errors, allow_empty=False)
        validation = _require_mapping(task, "validation", task_source, errors)
        _require_string_list(validation, "commands", f"{task_source}.validation", errors, allow_empty=False)
        success_conditions = _require_string_list(
            validation,
            "success_conditions",
            f"{task_source}.validation",
            errors,
            allow_empty=False,
        )
        _require_string_list(validation, "failure_conditions", f"{task_source}.validation", errors, allow_empty=False)
        for success_condition in success_conditions:
            if not _is_binary_condition(success_condition):
                errors.append(f"{task_source}.validation.success_conditions must be yes/no checkable.")
        for allowed_path in files_allowed:
            ownerships.append((task_source, allowed_path))

    commit_plan = _require_mapping_list(plan, "commit_plan", "planner_plan", errors)
    for index, commit in enumerate(commit_plan):
        commit_source = f"planner_plan.commit_plan[{index}]"
        message = _require_non_empty_string(commit, "message", commit_source, errors)
        _require_non_empty_string(commit, "why", commit_source, errors)
        _require_string_list(commit, "changes", commit_source, errors, allow_empty=False)
        _require_string_list(commit, "impact", commit_source, errors, allow_empty=False)
        if message and _is_vague_commit_message(message):
            errors.append(f"{commit_source}.message must be specific and reviewable.")

    final_commands = _require_string_list(final_validation, "commands", "planner_plan.final_validation", errors, allow_empty=False)
    final_success_conditions = _require_string_list(
        final_validation,
        "success_conditions",
        "planner_plan.final_validation",
        errors,
        allow_empty=False,
    )
    if "git status --short" not in final_commands:
        errors.append("planner_plan.final_validation.commands must include 'git status --short'.")
    for success_condition in final_success_conditions:
        if not _is_binary_condition(success_condition):
            errors.append("planner_plan.final_validation.success_conditions must be yes/no checkable.")

    for current_index, (current_source, current_path) in enumerate(ownerships):
        for peer_source, peer_path in ownerships[current_index + 1 :]:
            if _is_test_path(current_path) or _is_test_path(peer_path):
                continue
            if _paths_overlap(current_path, peer_path):
                errors.append(
                    "Non-test file ownership overlaps between "
                    f"{current_source} ({current_path}) and {peer_source} ({peer_path})."
                )

    return PlannerContractReport(valid=not errors, errors=tuple(errors))


def _build_task_specs(request: ProductRequest) -> list[dict[str, Any]]:
    task_specs: list[dict[str, Any]] = []
    must_haves = list(request.must_have)
    implementation_items = [item for item in must_haves if "test" not in item.lower()]

    for index, item in enumerate(implementation_items):
        task_specs.append(_build_capability_task(item=item, request=request, index=index))

    task_specs.append(
        {
            "id": "quality-validation",
            "owner": "quality_worker",
            "purpose": "Turn the acceptance criteria into automated validation for the MVP.",
            "files_allowed": ["tests/"],
            "deliverables": [
                "Add or update automated checks for the conversational scheduling flow.",
                "Verify that failing states are caught before review.",
            ],
            "validation_commands": _dedupe_list(list(request.validation.commands)),
            "success_conditions": [
                "The test command exits with status 0.",
                "The build command exits with status 0." if any("build" in command for command in request.validation.commands) else "The validation command exits with status 0.",
            ],
            "failure_conditions": [
                "A required test command exits with a non-zero status.",
                "The validation suite misses a required must-have behavior.",
            ],
        }
    )
    task_specs.append(
        {
            "id": "closeout-review",
            "owner": "docs_worker",
            "purpose": "Capture rollout notes, review points, and rollback guidance for human approval.",
            "files_allowed": ["docs/"],
            "deliverables": [
                "Summarize the MVP behavior, validation evidence, and rollback path.",
                "Document known limitations and review checkpoints before implementation proceeds.",
            ],
            "validation_commands": ["git status --short"],
            "success_conditions": [
                "The closeout notes list review points and a rollback path.",
                "git status --short produces no output beyond the expected worktree changes.",
            ],
            "failure_conditions": [
                "The review package is missing rollback guidance.",
                "git status --short shows unexpected repository changes.",
            ],
        }
    )
    return task_specs


def _build_capability_task(*, item: str, request: ProductRequest, index: int) -> dict[str, Any]:
    normalized = item.lower()
    slug = _slugify(item) or f"capability-{index + 1}"
    owner = f"{slug.replace('-', '_')}_worker"
    if "chat" in normalized or "input" in normalized:
        task_id = "chat-input-surface"
        owner = "ui_input_worker"
        files_allowed = ["src/chat_input/"]
        purpose = "Create the conversational entry surface that captures a natural-language task."
        deliverables = [
            "Accept a user-entered scheduling request from the interface.",
            "Preserve enough raw text for downstream task parsing.",
        ]
        success_conditions = [
            "A user can submit a natural-language task through the chat input.",
            "The captured input is forwarded for task parsing.",
        ]
    elif "parsing" in normalized or "parse" in normalized:
        task_id = "task-parser"
        owner = "parser_worker"
        files_allowed = ["src/task_parser/"]
        purpose = "Turn the conversational task text into structured scheduling fields."
        deliverables = [
            "Extract a task title, tag, time, and status from the user request.",
            "Handle mock-model parsing without adding a database dependency.",
        ]
        success_conditions = [
            "The parsed task contains title, tag, time, and status fields.",
            "The parsing flow works without a database dependency.",
        ]
    elif "table" in normalized or "render" in normalized or "frontend" in normalized:
        task_id = "task-table-rendering"
        owner = "presentation_worker"
        files_allowed = ["src/task_table/"]
        purpose = "Render the parsed task record in the user-facing task table."
        deliverables = [
            "Show the new task in the visible task table.",
            "Display the structured task fields from the parsing step.",
        ]
        success_conditions = [
            "The new task appears in the frontend table.",
            "The table shows title, tag, time, and status values.",
        ]
    else:
        task_id = slug
        files_allowed = [f"src/features/{slug}/"]
        purpose = f"Implement the must-have capability: {item}."
        deliverables = [f"Deliver the capability described as '{item}'.", f"Keep the implementation aligned with the product goal: {request.goal}."]
        success_conditions = [f"The capability '{item}' is present in the delivered MVP."]

    validation_commands = _dedupe_list(
        [command for command in request.validation.commands if "git status --short" not in command]
        or list(request.validation.commands)
    )
    return {
        "id": task_id,
        "owner": owner,
        "purpose": purpose,
        "files_allowed": files_allowed,
        "deliverables": deliverables,
        "validation_commands": validation_commands,
        "success_conditions": success_conditions,
        "failure_conditions": [
            f"The capability '{item}' is missing or incomplete.",
            "A required validation command exits with a non-zero status.",
        ],
    }


def _build_commit_plan(task_specs: Iterable[Mapping[str, Any]]) -> list[dict[str, Any]]:
    commits: list[dict[str, Any]] = []
    for spec in task_specs:
        task_id = str(spec["id"])
        if task_id == "chat-input-surface":
            message = "feat(chat): add conversational task entry surface"
        elif task_id == "task-parser":
            message = "feat(parser): structure natural-language task details"
        elif task_id == "task-table-rendering":
            message = "feat(tasks): render parsed tasks in the task table"
        elif task_id == "quality-validation":
            message = "test(mvp): cover conversational scheduling acceptance checks"
        elif task_id == "closeout-review":
            message = "docs(closeout): record rollout and rollback notes"
        else:
            message = f"feat(scope): deliver {task_id.replace('-', ' ')}"
        commits.append(
            {
                "message": message,
                "why": spec["purpose"],
                "changes": list(spec["deliverables"]),
                "impact": [f"Owns changes inside {path}." for path in spec["files_allowed"]],
            }
        )
    return commits


def _build_assumptions(request: ProductRequest) -> list[str]:
    assumptions = [
        "The first implementation should stay minimal and satisfy only the declared must-have capabilities.",
        "The listed validation commands are the source of truth for readiness.",
    ]
    assumptions.extend(f"Constraint preserved: {constraint}." for constraint in request.constraints)
    return _dedupe_list(assumptions)


def _build_risks(request: ProductRequest) -> list[str]:
    risks = ["Exact file paths may need human adjustment before worker execution begins."]
    risks.extend(f"Scope expansion risk: {item}." for item in request.out_of_scope)
    return _dedupe_list(risks)


def _require_mapping(
    payload: Mapping[str, Any],
    key: str,
    source: str,
    errors: list[str],
) -> Mapping[str, Any]:
    value = payload.get(key)
    if not isinstance(value, Mapping):
        errors.append(f"{source}.{key} must be a mapping.")
        return {}
    return value


def _require_non_empty_string(
    payload: Mapping[str, Any],
    key: str,
    source: str,
    errors: list[str],
) -> str:
    value = payload.get(key)
    if not isinstance(value, str) or not value.strip():
        errors.append(f"{source}.{key} must be a non-empty string.")
        return ""
    return value.strip()


def _require_string_list(
    payload: Mapping[str, Any],
    key: str,
    source: str,
    errors: list[str],
    *,
    allow_empty: bool,
) -> list[str]:
    value = payload.get(key)
    if not isinstance(value, list):
        errors.append(f"{source}.{key} must be a list of strings.")
        return []
    items: list[str] = []
    for index, item in enumerate(value):
        if not isinstance(item, str) or not item.strip():
            errors.append(f"{source}.{key}[{index}] must be a non-empty string.")
            continue
        items.append(item.strip())
    if not allow_empty and not items:
        errors.append(f"{source}.{key} must not be empty.")
    return items


def _require_mapping_list(
    payload: Mapping[str, Any],
    key: str,
    source: str,
    errors: list[str],
) -> list[Mapping[str, Any]]:
    value = payload.get(key)
    if not isinstance(value, list):
        errors.append(f"{source}.{key} must be a list of mappings.")
        return []
    items: list[Mapping[str, Any]] = []
    for index, item in enumerate(value):
        if not isinstance(item, Mapping):
            errors.append(f"{source}.{key}[{index}] must be a mapping.")
            continue
        items.append(item)
    if not items:
        errors.append(f"{source}.{key} must not be empty.")
    return items


def _is_vague_commit_message(message: str) -> bool:
    normalized = re.sub(r"\s+", " ", message.strip().lower())
    banned = {"update", "fix stuff", "changes", "misc"}
    return normalized in banned or any(normalized.endswith(f": {item}") for item in banned)


def _is_binary_condition(condition: str) -> bool:
    normalized = condition.lower()
    ambiguous_words = ("better", "appropriate", "nice", "good", "robust", "simple", "cleanly", "improved")
    if any(word in normalized for word in ambiguous_words):
        return False
    observable_markers = (
        "pass",
        "fail",
        "clean",
        "no output",
        "appear",
        "contain",
        "render",
        "show",
        "display",
        "has ",
        "submit",
        "forward",
        "list",
        "work",
        "exist",
        "exit",
        "return",
        "generated",
        "produce",
        "missing",
        "written",
    )
    return any(marker in normalized for marker in observable_markers)


def _paths_overlap(left: str, right: str) -> bool:
    left_path = _normalize_path(left)
    right_path = _normalize_path(right)
    return left_path == right_path or left_path in right_path.parents or right_path in left_path.parents


def _normalize_path(path: str) -> PurePosixPath:
    normalized = path.strip().strip("/")
    return PurePosixPath(normalized or ".")


def _is_test_path(path: str) -> bool:
    normalized = _normalize_path(path)
    return normalized.parts[:1] == ("tests",)


def _slugify(text: str) -> str:
    words = re.findall(r"[a-z0-9]+", text.lower())
    return "-".join(words[:6])


def _dedupe_list(items: Iterable[str]) -> list[str]:
    seen: set[str] = set()
    ordered: list[str] = []
    for item in items:
        normalized = item.strip()
        if not normalized or normalized in seen:
            continue
        seen.add(normalized)
        ordered.append(normalized)
    return ordered
