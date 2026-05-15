from __future__ import annotations

import json
import subprocess
import tempfile
from pathlib import Path
import unittest

from swarm_orchestrator.runtime import (
    MergeAutomationController,
    MultiWorkerSupervisorRequest,
    MultiWorkerSupervisorRunner,
    RealCodexWorkerValidationRunner,
    WorkerSummary,
    parse_yaml_mapping,
)

from tests.runtime_test_support import CommittingRuntime, init_repo
from tests.test_multi_worker_supervisor import build_worker_specs


class MergeAutomationTests(unittest.TestCase):
    def test_restricted_auto_merge_cherry_picks_single_commit_workers(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            repo_path = root / "repo"
            init_repo(repo_path)

            runner = MultiWorkerSupervisorRunner(
                worker_runner_factory=lambda _spec: RealCodexWorkerValidationRunner(
                    runtime=CommittingRuntime(commits_per_worker=1)
                )
            )
            result = runner.run(
                MultiWorkerSupervisorRequest(
                    repo_path=repo_path,
                    base_branch="main",
                    docker_image="agent-swarm-codex-runtime:local",
                    output_root=root / "runs",
                    final_gate_path=root / "reports" / "runtime" / "final_gate.yaml",
                    run_id="auto_merge_validation",
                    workers=build_worker_specs(),
                    auto_merge_enabled=True,
                )
            )

            self.assertTrue(result.passed)
            merge_gate = parse_yaml_mapping(result.merge_gate_path.read_text(encoding="utf-8"))
            merge_result = parse_yaml_mapping(result.merge_result_path.read_text(encoding="utf-8"))

            self.assertTrue(merge_gate["ready"])
            self.assertTrue(merge_gate["auto_merge_safe"])
            self.assertEqual(merge_result["status"], "applied")
            self.assertTrue(merge_result["applied"])
            self.assertEqual(
                [item["worker_id"] for item in merge_result["merged_workers"]],
                ["W01", "W02", "W03"],
            )
            self.assertTrue((repo_path / "w01-1.txt").exists())
            self.assertTrue((repo_path / "w02-1.txt").exists())
            self.assertTrue((repo_path / "w03-1.txt").exists())

    def test_restricted_auto_merge_refuses_multi_commit_workers(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            repo_path = root / "repo"
            init_repo(repo_path)

            runner = MultiWorkerSupervisorRunner(
                worker_runner_factory=lambda _spec: RealCodexWorkerValidationRunner(
                    runtime=CommittingRuntime(commits_per_worker=2)
                )
            )
            result = runner.run(
                MultiWorkerSupervisorRequest(
                    repo_path=repo_path,
                    base_branch="main",
                    docker_image="agent-swarm-codex-runtime:local",
                    output_root=root / "runs",
                    final_gate_path=root / "reports" / "runtime" / "final_gate.yaml",
                    run_id="auto_merge_blocked_validation",
                    workers=build_worker_specs(),
                    auto_merge_enabled=True,
                )
            )

            self.assertFalse(result.passed)
            merge_gate = parse_yaml_mapping(result.merge_gate_path.read_text(encoding="utf-8"))
            merge_result = parse_yaml_mapping(result.merge_result_path.read_text(encoding="utf-8"))
            final_gate = parse_yaml_mapping(result.final_gate_path.read_text(encoding="utf-8"))

            self.assertTrue(merge_gate["ready"])
            self.assertFalse(merge_gate["auto_merge_safe"])
            self.assertEqual(merge_result["status"], "blocked")
            codes = [item["code"] for item in merge_result["blockers"]]
            self.assertIn("AUTO_MERGE_UNSUPPORTED_COMMIT_RANGE", codes)
            self.assertEqual(final_gate["merge"]["status"], "blocked")

    def test_conflicting_auto_merge_rolls_back_to_original_base_sha(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            repo_path = root / "repo"
            init_repo(repo_path)
            self._exclude_artifacts(repo_path)

            first_sha, first_count = self._create_readme_change_branch(
                repo_path=repo_path,
                branch_name="worker/W01-conflict",
                replacement="worker one conflict",
                message="conflict one",
            )
            second_sha, second_count = self._create_readme_change_branch(
                repo_path=repo_path,
                branch_name="worker/W02-conflict",
                replacement="worker two conflict",
                message="conflict two",
            )

            before_sha = self._git_stdout(repo_path, "rev-parse", "main")
            artifact_root = repo_path / ".artifacts" / "conflict_validation"
            (artifact_root / "supervisor").mkdir(parents=True, exist_ok=True)
            controller = MergeAutomationController()
            evaluation = controller.generate_merge_gate(
                run_id="conflict_validation",
                repo_path=repo_path,
                artifact_root=artifact_root,
                base_branch="main",
                frozen_base_ref=before_sha,
                worker_order=("W01", "W02"),
                worker_summaries={
                    "W01": self._synthetic_summary(
                        artifact_root=artifact_root,
                        worker_id="W01",
                        branch_name="worker/W01-conflict",
                        commit_sha=first_sha,
                        commit_count=first_count,
                    ),
                    "W02": self._synthetic_summary(
                        artifact_root=artifact_root,
                        worker_id="W02",
                        branch_name="worker/W02-conflict",
                        commit_sha=second_sha,
                        commit_count=second_count,
                    ),
                },
                replay_source_run_id=None,
                auto_merge_enabled=True,
            )
            result = controller.execute_auto_merge(
                repo_path=repo_path,
                base_branch="main",
                evaluation=evaluation,
                auto_merge_enabled=True,
            )

            self.assertEqual(result["status"], "failed")
            self.assertEqual(self._git_stdout(repo_path, "rev-parse", "main"), before_sha)
            self.assertEqual(result["after_sha"], before_sha)
            codes = [item["code"] for item in result["blockers"]]
            self.assertIn("AUTO_MERGE_CHERRY_PICK_FAILED", codes)

    def _git_stdout(self, repo_path: Path, *parts: str) -> str:
        return subprocess.run(
            ["git", "-C", repo_path, *parts],
            check=True,
            capture_output=True,
            text=True,
        ).stdout.strip()

    def _exclude_artifacts(self, repo_path: Path) -> None:
        exclude_path = repo_path / ".git" / "info" / "exclude"
        lines = exclude_path.read_text(encoding="utf-8").splitlines()
        if ".artifacts/" not in lines:
            exclude_path.write_text("\n".join(lines + [".artifacts/"]).lstrip("\n") + "\n", encoding="utf-8")

    def _create_readme_change_branch(
        self,
        *,
        repo_path: Path,
        branch_name: str,
        replacement: str,
        message: str,
    ) -> tuple[str, int]:
        subprocess.run(
            ["git", "-C", repo_path, "checkout", "-b", branch_name, "main"],
            check=True,
            capture_output=True,
            text=True,
        )
        (repo_path / "README.md").write_text(replacement + "\n", encoding="utf-8")
        subprocess.run(["git", "-C", repo_path, "add", "README.md"], check=True, capture_output=True, text=True)
        subprocess.run(
            ["git", "-C", repo_path, "commit", "-m", message],
            check=True,
            capture_output=True,
            text=True,
        )
        commit_sha = self._git_stdout(repo_path, "rev-parse", "HEAD")
        commit_count = int(self._git_stdout(repo_path, "rev-list", "--count", "main..HEAD"))
        subprocess.run(["git", "-C", repo_path, "checkout", "main"], check=True, capture_output=True, text=True)
        return commit_sha, commit_count

    def _synthetic_summary(
        self,
        *,
        artifact_root: Path,
        worker_id: str,
        branch_name: str,
        commit_sha: str,
        commit_count: int,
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
                    f"commit_sha: {commit_sha}",
                    "summary: synthetic merge validation artifact",
                    "artifacts:",
                    "  - agent_result.yaml",
                    "",
                )
            ),
            encoding="utf-8",
        )
        validation_report_path = worker_dir / "worker-result.json"
        validation_report_path.write_text(json.dumps({"ok": True}, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        return WorkerSummary(
            passed=True,
            status="success",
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
            worker_state="SUCCESS_TRUSTED",
            artifact_trust_state="TRUSTED",
            reused_from_run_id=None,
        )


if __name__ == "__main__":
    unittest.main()
