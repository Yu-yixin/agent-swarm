from __future__ import annotations

from pathlib import Path
from typing import Any

from .yamlish import dump_yaml, parse_yaml_mapping


class SupervisorDigestGateGenerator:
    def generate(
        self,
        *,
        run_id: str,
        repo_path: Path,
        artifact_root: Path,
        final_gate_path: Path,
        cleanup: Any,
    ) -> dict[str, Any]:
        digest_path = artifact_root / "reactor" / "supervisor_digest.yaml"
        source_path = self._display_path(repo_path=repo_path, path=digest_path)
        blocking_failures: list[dict[str, str]] = []
        worker_count = 0
        success_count = 0
        failure_count = 0

        if not digest_path.exists():
            blocking_failures.append(
                {
                    "code": "REACTOR_DIGEST_MISSING",
                    "message": "supervisor_digest.yaml missing",
                }
            )
        else:
            try:
                digest = parse_yaml_mapping(digest_path.read_text(encoding="utf-8"))
            except ValueError as exc:
                blocking_failures.append(
                    {
                        "code": "REACTOR_DIGEST_INVALID",
                        "message": str(exc),
                    }
                )
            else:
                validation_error = self._validate_digest(run_id=run_id, digest=digest)
                if validation_error is not None:
                    blocking_failures.append(
                        {
                            "code": "REACTOR_DIGEST_INVALID",
                            "message": validation_error,
                        }
                    )
                else:
                    worker_count = digest["workers"]["total"]
                    success_count = digest["workers"]["success"]
                    failure_count = digest["workers"]["failed"]
                    for failure in digest["failures"]:
                        blocking_failures.append(
                            {
                                "code": failure["code"],
                                "message": failure["message"],
                            }
                        )

        passed = (
            not blocking_failures
            and cleanup.git_status_clean
            and not cleanup.orphan_worktrees
            and not cleanup.temp_prompt_files
        )
        payload = {
            "schema_version": "v1",
            "run_id": run_id,
            "passed": passed,
            "source": {
                "type": "reactor_digest",
                "path": source_path,
            },
            "worker_count": worker_count,
            "success_count": success_count,
            "failure_count": failure_count,
            "blocking_failures": blocking_failures,
            "cleanup": {
                "git_status_clean": cleanup.git_status_clean,
                "orphan_worktrees": cleanup.orphan_worktrees,
                "temp_prompt_files": cleanup.temp_prompt_files,
            },
        }
        final_gate_path.parent.mkdir(parents=True, exist_ok=True)
        final_gate_path.write_text(dump_yaml(payload), encoding="utf-8")
        return payload

    def _validate_digest(self, *, run_id: str, digest: dict[str, Any]) -> str | None:
        required = (
            "digest_version",
            "run_id",
            "workers",
            "validation",
            "metrics",
            "risk_summary",
            "failures",
            "compressed_findings",
            "merge_readiness",
        )
        missing = [key for key in required if key not in digest]
        if missing:
            return "supervisor_digest.yaml is missing required fields: " + ", ".join(missing)
        if digest["digest_version"] != "v1":
            return "supervisor_digest.yaml digest_version must be v1."
        if digest["run_id"] != run_id:
            return "supervisor_digest.yaml run_id does not match the request."
        workers = digest["workers"]
        if not isinstance(workers, dict):
            return "supervisor_digest.yaml workers must be a mapping."
        for key in ("total", "success", "failed"):
            if key not in workers or not isinstance(workers[key], int):
                return f"supervisor_digest.yaml workers.{key} must be an integer."
        validation = digest["validation"]
        if not isinstance(validation, dict):
            return "supervisor_digest.yaml validation must be a mapping."
        for key in (
            "all_artifacts_present",
            "all_artifacts_schema_valid",
            "all_workers_git_clean",
            "all_allowed_paths_only",
        ):
            if key not in validation or not isinstance(validation[key], bool):
                return f"supervisor_digest.yaml validation.{key} must be a boolean."
        if not isinstance(digest["failures"], list):
            return "supervisor_digest.yaml failures must be a list."
        return None

    def _display_path(self, *, repo_path: Path, path: Path) -> str:
        try:
            return str(path.relative_to(repo_path))
        except ValueError:
            return str(path)
