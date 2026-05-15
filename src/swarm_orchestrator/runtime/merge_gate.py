from __future__ import annotations

from dataclasses import dataclass
import json
from pathlib import Path
from typing import Any

from ..commands import run_command
from .yamlish import dump_yaml


@dataclass(frozen=True, slots=True)
class MergeCandidate:
    worker_id: str
    commit_sha: str
    commit_count: int
    validation_report_path: Path
    reused_from_run_id: str | None


@dataclass(slots=True)
class MergeGateEvaluation:
    gate_path: Path
    result_path: Path
    ready: bool
    auto_merge_safe: bool
    blockers: list[dict[str, str]]
    auto_merge_blockers: list[dict[str, str]]
    committed_workers: tuple[MergeCandidate, ...]
    noop_workers: tuple[str, ...]
    payload: dict[str, Any]


class MergeAutomationController:
    def generate_merge_gate(
        self,
        *,
        run_id: str,
        repo_path: Path,
        artifact_root: Path,
        base_branch: str,
        frozen_base_ref: str | None,
        worker_order: tuple[str, ...],
        worker_summaries: dict[str, Any],
        replay_source_run_id: str | None,
        auto_merge_enabled: bool,
    ) -> MergeGateEvaluation:
        gate_path = artifact_root / "supervisor" / "merge_gate.yaml"
        result_path = artifact_root / "supervisor" / "auto_merge_result.yaml"
        current_base_ref = self._git_stdout(repo_path=repo_path, parts=("rev-parse", base_branch))
        current_branch = self._git_stdout(repo_path=repo_path, parts=("symbolic-ref", "--short", "HEAD"))
        git_status = run_command(["git", "-C", repo_path, "status", "--short", "--untracked-files=all"]).stdout

        blockers: list[dict[str, str]] = []
        auto_merge_blockers: list[dict[str, str]] = []
        committed_workers: list[MergeCandidate] = []
        noop_workers: list[str] = []
        worker_payload: list[dict[str, Any]] = []

        for worker_id in worker_order:
            summary = worker_summaries[worker_id]
            worker_blockers: list[str] = []
            validation_report_path = summary.validation_report_path
            report_payload = self._load_json(validation_report_path)

            if summary.status != "success":
                worker_blockers.append(f"worker status is {summary.status}")
                blockers.append(
                    {
                        "code": "MERGE_WORKER_NOT_TRUSTED",
                        "message": f"{worker_id} is not merge-ready because its status is {summary.status}.",
                    }
                )
            if not validation_report_path.exists():
                worker_blockers.append("validation report missing")
                blockers.append(
                    {
                        "code": "MERGE_VALIDATION_REPORT_MISSING",
                        "message": f"{worker_id} validation report is missing.",
                    }
                )
            if report_payload is None:
                worker_blockers.append("validation report unreadable")
                blockers.append(
                    {
                        "code": "MERGE_VALIDATION_REPORT_INVALID",
                        "message": f"{worker_id} validation report could not be parsed.",
                    }
                )
            elif report_payload.get("ok") is not True:
                worker_blockers.append("worker validation did not pass")
                blockers.append(
                    {
                        "code": "MERGE_VALIDATION_FAILED",
                        "message": f"{worker_id} validation result is not ok=true.",
                    }
                )

            commit_count = summary.worker_commit_count
            if not isinstance(commit_count, int) or commit_count < 0:
                worker_blockers.append("worker commit count missing")
                blockers.append(
                    {
                        "code": "MERGE_COMMIT_COUNT_MISSING",
                        "message": f"{worker_id} does not expose a valid worker_commit_count.",
                    }
                )
                commit_count = 0

            commit_sha = summary.worker_head_sha
            if commit_count > 0:
                if not isinstance(commit_sha, str) or commit_sha == "":
                    worker_blockers.append("worker head sha missing")
                    blockers.append(
                        {
                            "code": "MERGE_COMMIT_SHA_MISSING",
                            "message": f"{worker_id} produced commits but has no worker_head_sha.",
                        }
                    )
                elif not self._git_commit_exists(repo_path=repo_path, commit_sha=commit_sha):
                    worker_blockers.append("worker head sha is not reachable")
                    blockers.append(
                        {
                            "code": "MERGE_COMMIT_MISSING",
                            "message": f"{worker_id} commit {commit_sha} is not available for merge.",
                        }
                    )
                else:
                    committed_workers.append(
                        MergeCandidate(
                            worker_id=worker_id,
                            commit_sha=commit_sha,
                            commit_count=commit_count,
                            validation_report_path=validation_report_path,
                            reused_from_run_id=summary.reused_from_run_id,
                        )
                    )
            else:
                noop_workers.append(worker_id)

            worker_payload.append(
                {
                    "worker_id": worker_id,
                    "status": summary.status,
                    "commit_sha": commit_sha,
                    "commit_count": commit_count,
                    "reused_from_run_id": summary.reused_from_run_id,
                    "validation_report_path": str(validation_report_path),
                    "blockers": worker_blockers,
                }
            )

        if current_branch != base_branch:
            auto_merge_blockers.append(
                {
                    "code": "AUTO_MERGE_BASE_BRANCH_NOT_CHECKED_OUT",
                    "message": f"Current branch is {current_branch!r}; expected {base_branch!r}.",
                }
            )
        if git_status.strip():
            auto_merge_blockers.append(
                {
                    "code": "AUTO_MERGE_GIT_DIRTY",
                    "message": "Repository must be clean before restricted auto-merge can run.",
                }
            )
        if current_base_ref != frozen_base_ref:
            auto_merge_blockers.append(
                {
                    "code": "AUTO_MERGE_BASE_BRANCH_MOVED",
                    "message": "Base branch moved after runtime freeze; refusing to auto-merge.",
                }
            )
        for candidate in committed_workers:
            if candidate.commit_count > 1:
                auto_merge_blockers.append(
                    {
                        "code": "AUTO_MERGE_UNSUPPORTED_COMMIT_RANGE",
                        "message": f"{candidate.worker_id} produced {candidate.commit_count} commits; v0 supports at most 1.",
                    }
                )

        ready = not blockers
        auto_merge_safe = ready and not auto_merge_blockers
        mode = "blocked"
        if ready and auto_merge_safe:
            mode = "auto_merge_safe" if committed_workers else "noop"
        elif ready:
            mode = "manual_review_required"

        payload = {
            "schema_version": "v1",
            "run_id": run_id,
            "base_branch": base_branch,
            "frozen_base_ref": frozen_base_ref,
            "current_base_ref": current_base_ref,
            "current_branch": current_branch,
            "ready": ready,
            "auto_merge_enabled": auto_merge_enabled,
            "auto_merge_safe": auto_merge_safe,
            "mode": mode,
            "replay_source_run_id": replay_source_run_id,
            "blockers": blockers,
            "auto_merge_blockers": auto_merge_blockers,
            "committed_workers": [candidate.worker_id for candidate in committed_workers],
            "noop_workers": noop_workers,
            "workers": worker_payload,
        }
        gate_path.write_text(dump_yaml(payload), encoding="utf-8")
        return MergeGateEvaluation(
            gate_path=gate_path,
            result_path=result_path,
            ready=ready,
            auto_merge_safe=auto_merge_safe,
            blockers=blockers,
            auto_merge_blockers=auto_merge_blockers,
            committed_workers=tuple(committed_workers),
            noop_workers=tuple(noop_workers),
            payload=payload,
        )

    def execute_auto_merge(
        self,
        *,
        repo_path: Path,
        base_branch: str,
        evaluation: MergeGateEvaluation,
        auto_merge_enabled: bool,
    ) -> dict[str, Any]:
        payload = {
            "schema_version": "v1",
            "run_id": evaluation.payload["run_id"],
            "base_branch": base_branch,
            "requested": auto_merge_enabled,
            "attempted": False,
            "applied": False,
            "status": "not_requested",
            "before_sha": self._git_stdout(repo_path=repo_path, parts=("rev-parse", base_branch)),
            "after_sha": self._git_stdout(repo_path=repo_path, parts=("rev-parse", base_branch)),
            "merged_workers": [],
            "noop_workers": list(evaluation.noop_workers),
            "blockers": [],
        }
        if not auto_merge_enabled:
            evaluation.result_path.write_text(dump_yaml(payload), encoding="utf-8")
            payload["result_path"] = evaluation.result_path
            return payload

        if not evaluation.ready:
            payload["status"] = "blocked"
            payload["blockers"] = list(evaluation.blockers)
            evaluation.result_path.write_text(dump_yaml(payload), encoding="utf-8")
            payload["result_path"] = evaluation.result_path
            return payload

        if not evaluation.auto_merge_safe:
            payload["status"] = "blocked"
            payload["blockers"] = list(evaluation.auto_merge_blockers)
            evaluation.result_path.write_text(dump_yaml(payload), encoding="utf-8")
            payload["result_path"] = evaluation.result_path
            return payload

        payload["attempted"] = True
        merged_workers: list[dict[str, str]] = []
        before_sha = payload["before_sha"]
        for candidate in evaluation.committed_workers:
            cherry_pick = run_command(["git", "-C", repo_path, "cherry-pick", candidate.commit_sha])
            if cherry_pick.return_code != 0:
                run_command(["git", "-C", repo_path, "cherry-pick", "--abort"])
                rollback_failed = False
                rollback_message = ""
                if before_sha is not None:
                    rollback = run_command(["git", "-C", repo_path, "reset", "--hard", before_sha])
                    rollback_failed = rollback.return_code != 0
                    rollback_message = rollback.stderr.strip() or rollback.stdout.strip()
                payload["status"] = "failed"
                payload["blockers"] = [
                    {
                        "code": "AUTO_MERGE_CHERRY_PICK_FAILED",
                        "message": (
                            f"Failed to cherry-pick {candidate.worker_id} ({candidate.commit_sha}): "
                            f"{cherry_pick.stderr.strip() or cherry_pick.stdout.strip() or 'unknown error'}"
                        ),
                    }
                ]
                if rollback_failed:
                    payload["blockers"].append(
                        {
                            "code": "AUTO_MERGE_ROLLBACK_FAILED",
                            "message": rollback_message or "Failed to restore the base branch after merge failure.",
                        }
                    )
                payload["after_sha"] = self._git_stdout(repo_path=repo_path, parts=("rev-parse", base_branch))
                evaluation.result_path.write_text(dump_yaml(payload), encoding="utf-8")
                payload["result_path"] = evaluation.result_path
                return payload
            merged_workers.append(
                {
                    "worker_id": candidate.worker_id,
                    "source_commit": candidate.commit_sha,
                    "applied_commit": self._git_stdout(repo_path=repo_path, parts=("rev-parse", "HEAD")) or "",
                }
            )

        payload["merged_workers"] = merged_workers
        payload["after_sha"] = self._git_stdout(repo_path=repo_path, parts=("rev-parse", base_branch))
        payload["status"] = "applied" if merged_workers else "noop"
        payload["applied"] = True
        evaluation.result_path.write_text(dump_yaml(payload), encoding="utf-8")
        payload["result_path"] = evaluation.result_path
        return payload

    def _git_stdout(self, *, repo_path: Path, parts: tuple[str, ...]) -> str | None:
        result = run_command(["git", "-C", repo_path, *parts])
        if result.return_code != 0:
            return None
        return result.stdout.strip() or None

    def _git_commit_exists(self, *, repo_path: Path, commit_sha: str) -> bool:
        result = run_command(["git", "-C", repo_path, "cat-file", "-e", f"{commit_sha}^{{commit}}"])
        return result.return_code == 0

    def _load_json(self, path: Path) -> dict[str, Any] | None:
        if not path.exists():
            return None
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            return None
        if not isinstance(payload, dict):
            return None
        return payload
