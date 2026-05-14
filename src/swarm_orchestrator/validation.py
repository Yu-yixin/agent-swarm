from __future__ import annotations

import json
from pathlib import Path

from .commands import run_shell
from .models import (
    ValidationCommandResult,
    ValidationFeedback,
    ValidationResult,
    WorkerRuntimeContext,
    WorkerTask,
    to_jsonable,
)


class ValidationRunner:
    def run(self, task: WorkerTask, context: WorkerRuntimeContext) -> ValidationResult:
        if context.dry_run:
            return ValidationResult(
                passed=True,
                command_results=tuple(
                    ValidationCommandResult(
                        command=command,
                        return_code=0,
                        stdout="dry-run: validation skipped",
                        stderr="",
                        skipped=True,
                    )
                    for command in task.validation_commands
                ),
            )

        command_results: list[ValidationCommandResult] = []
        passed = True
        for command in task.validation_commands:
            result = run_shell(command, cwd=context.worktree_path)
            command_results.append(
                ValidationCommandResult(
                    command=command,
                    return_code=result.return_code,
                    stdout=result.stdout,
                    stderr=result.stderr,
                )
            )
            if result.return_code != 0:
                passed = False

        return ValidationResult(passed=passed, command_results=tuple(command_results))


class ValidationFeedbackRouter:
    def route(
        self,
        *,
        task: WorkerTask,
        context: WorkerRuntimeContext,
        validation_result: ValidationResult,
    ) -> ValidationFeedback:
        context.worker_root.mkdir(parents=True, exist_ok=True)
        feedback_file = context.worker_root / "validation-feedback.json"

        if validation_result.passed:
            summary = "Validation passed."
        else:
            failed_commands = [
                command.command
                for command in validation_result.command_results
                if command.return_code != 0
            ]
            summary = "Validation failed for commands: " + ", ".join(failed_commands)

        payload = {
            "worker_id": task.task_id,
            "passed": validation_result.passed,
            "summary": summary,
            "results": to_jsonable(validation_result.command_results),
        }
        feedback_file.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        return ValidationFeedback(
            worker_id=task.task_id,
            passed=validation_result.passed,
            summary=summary,
            feedback_file=feedback_file,
        )
