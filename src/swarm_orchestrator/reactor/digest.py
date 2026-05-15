from __future__ import annotations

from pathlib import Path
from typing import Any

from ..runtime.yamlish import dump_yaml, parse_yaml_mapping


class ReactorDigestGenerator:
    def generate(self, *, run_id: str, artifact_root: Path) -> Path:
        workers_root = artifact_root / "workers"
        reactor_root = artifact_root / "reactor"
        trace_path = artifact_root / "supervisor" / "dag_execution_trace.yaml"
        reactor_root.mkdir(parents=True, exist_ok=True)

        trace_payload = self._read_trace(trace_path)
        worker_states = self._worker_states_from_trace(trace_payload, workers_root)
        execution_layers = self._execution_layers_from_trace(trace_payload, worker_states)
        worker_dirs = [
            workers_root / worker_id
            for worker_id, state in worker_states.items()
            if state["state"] in {"success", "failure"} and (workers_root / worker_id).is_dir()
        ]
        failures: list[dict[str, str]] = []
        findings: list[dict[str, str]] = []
        success_count = 0
        total_duration_ms = 0
        max_worker_duration_ms = 0
        total_artifact_bytes = 0
        all_artifacts_present = True
        all_artifacts_schema_valid = True
        all_workers_git_clean = True
        all_allowed_paths_only = True
        completed_workers: list[str] = []
        failed_workers: list[dict[str, str]] = []
        blocked_workers: list[dict[str, str]] = []

        for worker_dir in worker_dirs:
            worker_id = worker_dir.name
            worker_failures: list[dict[str, str]] = []
            agent_payload = self._read_required_artifact(
                worker_id=worker_id,
                path=worker_dir / "agent_result.yaml",
                missing_code="ARTIFACT_MISSING",
                invalid_code="ARTIFACT_INVALID",
                validator=self._validate_agent_result,
                failures=worker_failures,
            )
            verification_payload = self._read_required_artifact(
                worker_id=worker_id,
                path=worker_dir / "verification.yaml",
                missing_code="VERIFICATION_ARTIFACT_MISSING",
                invalid_code="VERIFICATION_ARTIFACT_INVALID",
                validator=self._validate_verification,
                failures=worker_failures,
            )
            metrics_payload = self._read_required_artifact(
                worker_id=worker_id,
                path=worker_dir / "metrics.yaml",
                missing_code="METRICS_ARTIFACT_MISSING",
                invalid_code="METRICS_ARTIFACT_INVALID",
                validator=self._validate_metrics,
                failures=worker_failures,
            )

            for failure in worker_failures:
                if failure["code"].endswith("_MISSING") or failure["code"] == "ARTIFACT_MISSING":
                    all_artifacts_present = False
                all_artifacts_schema_valid = False
            failures.extend(worker_failures)

            if verification_payload is not None:
                checks = verification_payload["checks"]
                all_workers_git_clean = all_workers_git_clean and checks["git_clean"]
                all_allowed_paths_only = all_allowed_paths_only and checks["allowed_paths_only"]
            else:
                all_workers_git_clean = False
                all_allowed_paths_only = False

            if metrics_payload is not None:
                worker_total_duration = metrics_payload["duration_ms"]["total"]
                total_duration_ms += worker_total_duration
                max_worker_duration_ms = max(max_worker_duration_ms, worker_total_duration)
                total_artifact_bytes += sum(metrics_payload["artifact_bytes"].values())

            if not worker_failures and verification_payload is not None and verification_payload["status"] == "success":
                success_count += 1
                completed_workers.append(worker_id)
                findings.append({"worker_id": worker_id, "finding": "worker completed successfully"})
            elif worker_failures:
                findings.append({"worker_id": worker_id, "finding": worker_failures[0]["message"]})
            else:
                findings.append({"worker_id": worker_id, "finding": "worker reported failure"})

        for worker_id, state in worker_states.items():
            state_name = str(state["state"])
            reason = self._trace_reason(state)
            if state_name == "failure":
                failed_workers.append(
                    {
                        "worker_id": worker_id,
                        "reason": reason,
                    }
                )
                failures.append(
                    {
                        "worker_id": worker_id,
                        "code": reason,
                        "message": f"{worker_id} failed with {reason}",
                    }
                )
                findings.append({"worker_id": worker_id, "finding": f"worker failed: {reason}"})
            elif state_name == "blocked":
                blocked_workers.append(
                    {
                        "worker_id": worker_id,
                        "reason": reason,
                    }
                )
                failures.append(
                    {
                        "worker_id": worker_id,
                        "code": reason,
                        "message": f"{worker_id} blocked with {reason}",
                    }
                )
                findings.append({"worker_id": worker_id, "finding": f"worker blocked: {reason}"})

        total_workers = len(worker_states)
        worker_failure_count = len(failed_workers) + len(blocked_workers)

        digest = {
            "digest_version": "v1",
            "run_id": run_id,
            "workers": {
                "total": total_workers,
                "success": success_count,
                "failed": worker_failure_count,
            },
            "validation": {
                "all_artifacts_present": all_artifacts_present,
                "all_artifacts_schema_valid": all_artifacts_schema_valid,
                "all_workers_git_clean": all_workers_git_clean,
                "all_allowed_paths_only": all_allowed_paths_only,
            },
            "dag": {
                "total_workers": total_workers,
                "completed": completed_workers,
                "blocked": blocked_workers,
                "failed": failed_workers,
                "execution_layers": execution_layers,
            },
            "dag_metrics": {
                "max_parallelism": max((len(layer) for layer in execution_layers), default=0),
                "critical_path_length": len(execution_layers),
                "blocked_worker_count": len(blocked_workers),
            },
            "metrics": {
                "total_duration_ms": total_duration_ms,
                "max_worker_duration_ms": max_worker_duration_ms,
                "total_artifact_bytes": total_artifact_bytes,
            },
            "risk_summary": {
                "high": len(failures),
                "medium": 0,
                "low": 0,
            },
            "failures": failures,
            "compressed_findings": findings,
            "merge_readiness": {
                "ready": False,
                "reason": ["automatic merge is out of scope for reactor-artifact-bus-v1"],
            },
        }
        digest_path = reactor_root / "supervisor_digest.yaml"
        digest_path.write_text(dump_yaml(digest), encoding="utf-8")
        return digest_path

    def _read_trace(self, path: Path) -> dict[str, Any]:
        if not path.exists():
            return {}
        try:
            return parse_yaml_mapping(path.read_text(encoding="utf-8"))
        except ValueError:
            return {}

    def _worker_states_from_trace(self, trace: dict[str, Any], workers_root: Path) -> dict[str, dict[str, Any]]:
        payload = trace.get("worker_states")
        if isinstance(payload, dict):
            return {str(worker_id): value for worker_id, value in payload.items() if isinstance(value, dict)}
        worker_ids = sorted(path.name for path in workers_root.iterdir() if path.is_dir()) if workers_root.exists() else []
        return {worker_id: {"state": "success"} for worker_id in worker_ids}

    def _execution_layers_from_trace(
        self,
        trace: dict[str, Any],
        worker_states: dict[str, dict[str, Any]],
    ) -> list[list[str]]:
        payload = trace.get("execution_layers")
        if isinstance(payload, list):
            layers: list[list[str]] = []
            for item in payload:
                if isinstance(item, list):
                    layers.append([str(worker_id) for worker_id in item])
            if layers:
                return layers
        return [list(worker_states)] if worker_states else []

    def _trace_reason(self, state: dict[str, Any]) -> str:
        reason = state.get("reason")
        if isinstance(reason, str) and reason:
            return reason
        return "UNKNOWN"

    def _read_required_artifact(
        self,
        *,
        worker_id: str,
        path: Path,
        missing_code: str,
        invalid_code: str,
        validator,
        failures: list[dict[str, str]],
    ) -> dict[str, Any] | None:
        if not path.exists():
            failures.append(
                {
                    "worker_id": worker_id,
                    "code": missing_code,
                    "message": f"{path.name} missing",
                }
            )
            return None
        try:
            payload = parse_yaml_mapping(path.read_text(encoding="utf-8"))
        except ValueError as exc:
            failures.append(
                {
                    "worker_id": worker_id,
                    "code": invalid_code,
                    "message": str(exc),
                }
            )
            return None

        validation_error = validator(worker_id=worker_id, payload=payload)
        if validation_error is not None:
            failures.append(
                {
                    "worker_id": worker_id,
                    "code": invalid_code,
                    "message": validation_error,
                }
            )
            return None
        return payload

    def _validate_agent_result(self, *, worker_id: str, payload: dict[str, Any]) -> str | None:
        required = ("status", "worker_id", "task_id", "commit_sha", "summary", "artifacts")
        missing = [key for key in required if key not in payload]
        if missing:
            return "agent_result.yaml is missing required fields: " + ", ".join(missing)
        if payload["worker_id"] != worker_id:
            return "agent_result.yaml worker_id does not match its artifact directory."
        if payload["status"] != "success":
            return "agent_result.yaml status must be 'success'."
        if not isinstance(payload["artifacts"], list) or "agent_result.yaml" not in payload["artifacts"]:
            return "agent_result.yaml artifacts must include agent_result.yaml."
        return None

    def _validate_verification(self, *, worker_id: str, payload: dict[str, Any]) -> str | None:
        required = ("schema_version", "worker_id", "task_id", "status", "checks", "tests", "failures")
        missing = [key for key in required if key not in payload]
        if missing:
            return "verification.yaml is missing required fields: " + ", ".join(missing)
        if payload["schema_version"] != "v1":
            return "verification.yaml schema_version must be v1."
        if payload["worker_id"] != worker_id:
            return "verification.yaml worker_id does not match its artifact directory."
        if payload["status"] not in {"success", "failure"}:
            return "verification.yaml status must be success or failure."
        checks = payload["checks"]
        tests = payload["tests"]
        if not isinstance(checks, dict) or not isinstance(tests, dict) or not isinstance(payload["failures"], list):
            return "verification.yaml checks/tests/failures blocks are invalid."
        for key in ("artifact_contract_valid", "git_clean", "allowed_paths_only", "cleanup_invariants_passed"):
            if key not in checks or not isinstance(checks[key], bool):
                return f"verification.yaml checks.{key} must be a boolean."
        if not isinstance(tests.get("passed"), bool):
            return "verification.yaml tests.passed must be a boolean."
        if not isinstance(tests.get("count"), int):
            return "verification.yaml tests.count must be an integer."
        if tests.get("command", None) is not None and not isinstance(tests.get("command"), str):
            return "verification.yaml tests.command must be a string or null."
        return None

    def _validate_metrics(self, *, worker_id: str, payload: dict[str, Any]) -> str | None:
        required = ("schema_version", "worker_id", "task_id", "duration_ms", "artifact_bytes", "exit_codes")
        missing = [key for key in required if key not in payload]
        if missing:
            return "metrics.yaml is missing required fields: " + ", ".join(missing)
        if payload["schema_version"] != "v1":
            return "metrics.yaml schema_version must be v1."
        if payload["worker_id"] != worker_id:
            return "metrics.yaml worker_id does not match its artifact directory."
        for block_name, keys in (
            ("duration_ms", ("total", "container_startup", "codex_exec", "artifact_collection")),
            ("artifact_bytes", ("agent_result", "verification", "metrics")),
            ("exit_codes", ("codex", "container")),
        ):
            block = payload.get(block_name)
            if not isinstance(block, dict):
                return f"metrics.yaml {block_name} must be a mapping."
            for key in keys:
                if key not in block or not isinstance(block[key], int):
                    return f"metrics.yaml {block_name}.{key} must be an integer."
        return None
