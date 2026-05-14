from __future__ import annotations

from pathlib import Path
import shutil

from .commands import run_command, shell_join
from .models import OrchestrationSpec, WorkerTask, WorktreePlan


class GitDisciplineError(RuntimeError):
    """Raised when repo hygiene or worktree discipline checks fail."""


class WorktreeManager:
    def ensure_repo_ready(self, spec: OrchestrationSpec) -> None:
        if spec.skip_repo_checks:
            return

        repo_path = spec.repo_path
        if not repo_path.exists():
            raise GitDisciplineError(f"Repo path does not exist: {repo_path}")

        top_level = run_command(["git", "-C", repo_path, "rev-parse", "--show-toplevel"])
        if top_level.return_code != 0:
            raise GitDisciplineError(top_level.stderr.strip() or "Target path is not a git repo.")

        branch_check = run_command(
            ["git", "-C", repo_path, "rev-parse", "--verify", spec.base_branch]
        )
        if branch_check.return_code != 0:
            raise GitDisciplineError(
                f"Base branch '{spec.base_branch}' was not found in {repo_path}."
            )

        if spec.allow_dirty_repo:
            return

        status = run_command(["git", "-C", repo_path, "status", "--porcelain"])
        if status.return_code != 0:
            raise GitDisciplineError(status.stderr.strip() or "Unable to read git status.")
        if status.stdout.strip():
            raise GitDisciplineError(
                "Repository is not clean. Commit or stash local changes before orchestration."
            )

    def prepare_worktree(self, spec: OrchestrationSpec, worker: WorkerTask) -> WorktreePlan:
        worktree_path = spec.run_root / "worktrees" / worker.task_id
        branch_name = f"swarm/{spec.run_id}/{worker.task_id}"
        create_commands = (
            shell_join(
                [
                    "git",
                    "-C",
                    spec.repo_path,
                    "worktree",
                    "add",
                    "-b",
                    branch_name,
                    worktree_path,
                    spec.base_branch,
                ]
            ),
        )
        cleanup_commands = (
            shell_join(["git", "-C", spec.repo_path, "worktree", "remove", "--force", worktree_path]),
            shell_join(["git", "-C", spec.repo_path, "branch", "-D", branch_name]),
        )
        plan = WorktreePlan(
            worker_id=worker.task_id,
            worktree_path=worktree_path,
            branch_name=branch_name,
            create_commands=create_commands,
            cleanup_commands=cleanup_commands,
            created=False,
        )

        if spec.dry_run:
            return plan

        branch_exists = run_command(
            ["git", "-C", spec.repo_path, "show-ref", "--verify", f"refs/heads/{branch_name}"]
        )
        if branch_exists.return_code == 0:
            raise GitDisciplineError(
                f"Branch '{branch_name}' already exists. Use a new run_id or clean up prior runs."
            )

        if worktree_path.exists():
            raise GitDisciplineError(
                f"Worktree path already exists for worker '{worker.task_id}': {worktree_path}"
            )

        worktree_path.parent.mkdir(parents=True, exist_ok=True)
        create_result = run_command(
            [
                "git",
                "-C",
                spec.repo_path,
                "worktree",
                "add",
                "-b",
                branch_name,
                worktree_path,
                spec.base_branch,
            ]
        )
        if create_result.return_code != 0:
            raise GitDisciplineError(
                create_result.stderr.strip() or f"Failed to create worktree for '{worker.task_id}'."
            )

        plan.created = True
        return plan

    def cleanup_worktree(self, spec: OrchestrationSpec, plan: WorktreePlan) -> bool:
        if spec.dry_run:
            return False

        removed_anything = False
        if plan.worktree_path.exists():
            remove_result = run_command(
                ["git", "-C", spec.repo_path, "worktree", "remove", "--force", plan.worktree_path]
            )
            if remove_result.return_code != 0:
                shutil.rmtree(plan.worktree_path, ignore_errors=True)
            removed_anything = True

        delete_branch = run_command(["git", "-C", spec.repo_path, "branch", "-D", plan.branch_name])
        if delete_branch.return_code == 0:
            removed_anything = True

        return removed_anything
