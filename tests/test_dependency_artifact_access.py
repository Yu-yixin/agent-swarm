from __future__ import annotations

import stat
import tempfile
from pathlib import Path
import unittest

from swarm_orchestrator.runtime import ArtifactBus, ArtifactDependency, ArtifactBusError

from tests.runtime_test_support import init_repo


class DependencyArtifactAccessTests(unittest.TestCase):
    def test_declared_artifact_accessible(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            repo_path = root / "repo"
            bus = self._seed_bus(repo_path)

            snapshot = bus.stage_dependency_inputs(
                worker_id="W02",
                consumes=(ArtifactDependency(worker_id="W01", artifact="base_summary.yaml"),),
                completed_workers=frozenset({"W01"}),
            )

            self.assertIsNotNone(snapshot)
            self.assertTrue((snapshot.input_dir / "W01" / "base_summary.yaml").exists())

    def test_undeclared_artifact_inaccessible(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            repo_path = root / "repo"
            bus = self._seed_bus(repo_path)

            snapshot = bus.stage_dependency_inputs(
                worker_id="W02",
                consumes=(ArtifactDependency(worker_id="W01", artifact="base_summary.yaml"),),
                completed_workers=frozenset({"W01"}),
            )

            self.assertIsNotNone(snapshot)
            self.assertFalse((snapshot.input_dir / "W01" / "secret.yaml").exists())

    def test_upstream_mutation_blocked(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            repo_path = root / "repo"
            bus = self._seed_bus(repo_path)

            snapshot = bus.stage_dependency_inputs(
                worker_id="W02",
                consumes=(ArtifactDependency(worker_id="W01", artifact="base_summary.yaml"),),
                completed_workers=frozenset({"W01"}),
            )
            assert snapshot is not None
            mode = snapshot.files[("W01", "base_summary.yaml")].stat().st_mode

            self.assertEqual(mode & stat.S_IWUSR, 0)

    def test_dependency_snapshots_deterministic(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            first_repo = root / "repo-a"
            second_repo = root / "repo-b"
            first_bus = self._seed_bus(first_repo)
            second_bus = self._seed_bus(second_repo)

            first_snapshot = first_bus.stage_dependency_inputs(
                worker_id="W02",
                consumes=(ArtifactDependency(worker_id="W01", artifact="base_summary.yaml"),),
                completed_workers=frozenset({"W01"}),
            )
            second_snapshot = second_bus.stage_dependency_inputs(
                worker_id="W02",
                consumes=(ArtifactDependency(worker_id="W01", artifact="base_summary.yaml"),),
                completed_workers=frozenset({"W01"}),
            )
            assert first_snapshot is not None and second_snapshot is not None

            self.assertEqual(
                (first_snapshot.input_dir / "W01" / "base_summary.yaml").read_text(encoding="utf-8"),
                (second_snapshot.input_dir / "W01" / "base_summary.yaml").read_text(encoding="utf-8"),
            )

    def test_dependency_artifact_copy_isolated(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            repo_path = root / "repo"
            bus = self._seed_bus(repo_path)

            snapshot = bus.stage_dependency_inputs(
                worker_id="W02",
                consumes=(ArtifactDependency(worker_id="W01", artifact="base_summary.yaml"),),
                completed_workers=frozenset({"W01"}),
            )
            assert snapshot is not None
            copy_path = snapshot.input_dir / "W01" / "base_summary.yaml"
            source_path = repo_path / ".artifacts" / "dependency-dag" / "workers" / "W01" / "base_summary.yaml"

            copy_path.chmod(stat.S_IRUSR | stat.S_IWUSR)
            copy_path.write_text("mutated\n", encoding="utf-8")

            self.assertEqual(source_path.read_text(encoding="utf-8"), "base: W01\n")

    def test_dependency_not_ready_fails_deterministically(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            repo_path = root / "repo"
            bus = self._seed_bus(repo_path)

            with self.assertRaises(ArtifactBusError) as context:
                bus.stage_dependency_inputs(
                    worker_id="W02",
                    consumes=(ArtifactDependency(worker_id="W01", artifact="base_summary.yaml"),),
                    completed_workers=frozenset(),
                )

            self.assertEqual(context.exception.code, "DEPENDENCY_NOT_READY")

    def _seed_bus(self, repo_path: Path) -> ArtifactBus:
        init_repo(repo_path)
        bus = ArtifactBus(repo_path=repo_path, root=repo_path / ".artifacts" / "dependency-dag")
        worker_root = repo_path.parent / "worker"
        worker_root.mkdir(parents=True, exist_ok=True)
        (worker_root / "agent_result.yaml").write_text("ok\n", encoding="utf-8")
        (worker_root / "verification.yaml").write_text("ok\n", encoding="utf-8")
        (worker_root / "metrics.yaml").write_text("ok\n", encoding="utf-8")
        (worker_root / "base_summary.yaml").write_text("base: W01\n", encoding="utf-8")
        (worker_root / "secret.yaml").write_text("secret: hidden\n", encoding="utf-8")
        bus.collect_worker_artifacts(
            worker_id="W01",
            worker_root=worker_root,
            required_files=("agent_result.yaml", "verification.yaml", "metrics.yaml", "base_summary.yaml"),
        )
        return bus


if __name__ == "__main__":
    unittest.main()
