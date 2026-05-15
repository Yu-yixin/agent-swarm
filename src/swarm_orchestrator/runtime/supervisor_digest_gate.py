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
        recovery_decision_path: Path | None = None,
        replay_execution_trace_path: Path | None = None,
        merge_gate_path: Path | None = None,
        merge_result_path: Path | None = None,
        auto_merge_enabled: bool = False,
    ) -> dict[str, Any]:
        digest_path = artifact_root / "reactor" / "supervisor_digest.yaml"
        source_path = self._display_path(repo_path=repo_path, path=digest_path)
        blocking_failures: list[dict[str, str]] = []
        worker_count = 0
        success_count = 0
        failure_count = 0
        dag_summary = {
            "passed": False,
            "total_workers": 0,
            "completed_workers": 0,
            "blocked_workers": 0,
            "failed_workers": 0,
            "execution_layers": [],
        }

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
                    dag_summary = self._dag_summary(digest)
                    for failure in digest["failures"]:
                        blocking_failures.append(
                            {
                                "code": failure["code"],
                                "message": failure["message"],
                            }
                        )
                    blocking_failures.extend(self._dag_blocking_failures(dag_summary))

        passed = (
            not blocking_failures
            and cleanup.git_status_clean
            and not cleanup.orphan_worktrees
            and not cleanup.temp_prompt_files
        )
        recovery = self._recovery_summary(
            repo_path=repo_path,
            artifact_root=artifact_root,
            recovery_decision_path=recovery_decision_path,
            replay_execution_trace_path=replay_execution_trace_path,
        )
        merge = self._merge_summary(
            repo_path=repo_path,
            artifact_root=artifact_root,
            merge_gate_path=merge_gate_path,
            merge_result_path=merge_result_path,
            auto_merge_enabled=auto_merge_enabled,
        )
        if auto_merge_enabled and merge["applied"] is not True:
            passed = False
            blocking_failures.append(
                {
                    "code": "AUTO_MERGE_NOT_APPLIED",
                    "message": "Restricted auto-merge was requested but did not complete successfully.",
                }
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
            "dag": {
                **dag_summary,
                "passed": not self._dag_blocking_failures(dag_summary),
            },
            "blocking_failures": blocking_failures,
            "cleanup": {
                "git_status_clean": cleanup.git_status_clean,
                "orphan_worktrees": cleanup.orphan_worktrees,
                "temp_prompt_files": cleanup.temp_prompt_files,
            },
            "recovery": recovery,
            "merge": merge,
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
            "dag",
            "dag_metrics",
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
        dag = digest["dag"]
        if not isinstance(dag, dict):
            return "supervisor_digest.yaml dag must be a mapping."
        if "total_workers" not in dag or not isinstance(dag["total_workers"], int):
            return "supervisor_digest.yaml dag.total_workers must be an integer."
        for key in ("completed", "blocked", "failed", "execution_layers"):
            if key not in dag or not isinstance(dag[key], list):
                return f"supervisor_digest.yaml dag.{key} must be a list."
        dag_metrics = digest["dag_metrics"]
        if not isinstance(dag_metrics, dict):
            return "supervisor_digest.yaml dag_metrics must be a mapping."
        for key in ("max_parallelism", "critical_path_length", "blocked_worker_count"):
            if key not in dag_metrics or not isinstance(dag_metrics[key], int):
                return f"supervisor_digest.yaml dag_metrics.{key} must be an integer."
        if not isinstance(digest["failures"], list):
            return "supervisor_digest.yaml failures must be a list."
        return None

    def _dag_summary(self, digest: dict[str, Any]) -> dict[str, Any]:
        dag = digest["dag"]
        return {
            "total_workers": dag["total_workers"],
            "completed_workers": len(dag["completed"]),
            "blocked_workers": len(dag["blocked"]),
            "failed_workers": len(dag["failed"]),
            "execution_layers": dag["execution_layers"],
        }

    def _dag_blocking_failures(self, dag_summary: dict[str, Any]) -> list[dict[str, str]]:
        failures: list[dict[str, str]] = []
        if dag_summary["blocked_workers"] > 0:
            failures.append(
                {
                    "code": "DAG_BLOCKED_WORKERS_PRESENT",
                    "message": f"Blocked DAG workers present: {dag_summary['blocked_workers']}",
                }
            )
        if dag_summary["failed_workers"] > 0:
            failures.append(
                {
                    "code": "DAG_FAILED_WORKERS_PRESENT",
                    "message": f"Failed DAG workers present: {dag_summary['failed_workers']}",
                }
            )
        if dag_summary["completed_workers"] != dag_summary["total_workers"]:
            failures.append(
                {
                    "code": "DAG_EXECUTION_INCOMPLETE",
                    "message": (
                        "DAG execution incomplete: "
                        f"{dag_summary['completed_workers']} of {dag_summary['total_workers']} completed"
                    ),
                }
            )
        if dag_summary["total_workers"] > 0 and not dag_summary["execution_layers"]:
            failures.append(
                {
                    "code": "DAG_EXECUTION_INCOMPLETE",
                    "message": "DAG execution layers are missing.",
                }
            )
        return failures

    def _display_path(self, *, repo_path: Path, path: Path) -> str:
        try:
            return str(path.relative_to(repo_path))
        except ValueError:
            return str(path)

    def _recovery_summary(
        self,
        *,
        repo_path: Path,
        artifact_root: Path,
        recovery_decision_path: Path | None,
        replay_execution_trace_path: Path | None,
    ) -> dict[str, Any]:
        decision_path = recovery_decision_path or (artifact_root / "supervisor" / "recovery_decision.yaml")
        trace_path = replay_execution_trace_path or (artifact_root / "supervisor" / "replay_execution_trace.yaml")
        decision = self._load_mapping(decision_path)
        summary = decision.get("summary") if isinstance(decision.get("summary"), dict) else {}
        return {
            "decision_path": self._display_path(repo_path=repo_path, path=decision_path),
            "execution_trace_path": self._display_path(repo_path=repo_path, path=trace_path),
            "source_run_id": decision.get("source_run_id"),
            "reusable_workers": summary.get("reusable_workers", []),
            "rerun_workers": summary.get("rerun_workers", []),
            "blocked_workers": summary.get("blocked_workers", []),
        }

    def _merge_summary(
        self,
        *,
        repo_path: Path,
        artifact_root: Path,
        merge_gate_path: Path | None,
        merge_result_path: Path | None,
        auto_merge_enabled: bool,
    ) -> dict[str, Any]:
        gate_path = merge_gate_path or (artifact_root / "supervisor" / "merge_gate.yaml")
        result_path = merge_result_path or (artifact_root / "supervisor" / "auto_merge_result.yaml")
        gate = self._load_mapping(gate_path)
        result = self._load_mapping(result_path)
        return {
            "gate_path": self._display_path(repo_path=repo_path, path=gate_path),
            "result_path": self._display_path(repo_path=repo_path, path=result_path),
            "ready": gate.get("ready"),
            "auto_merge_enabled": auto_merge_enabled,
            "auto_merge_safe": gate.get("auto_merge_safe"),
            "mode": gate.get("mode"),
            "committed_workers": gate.get("committed_workers", []),
            "noop_workers": gate.get("noop_workers", []),
            "applied": result.get("applied"),
            "status": result.get("status"),
            "blockers": result.get("blockers", gate.get("blockers", [])),
        }

    def _load_mapping(self, path: Path) -> dict[str, Any]:
        if not path.exists():
            return {}
        try:
            return parse_yaml_mapping(path.read_text(encoding="utf-8"))
        except ValueError:
            return {}
