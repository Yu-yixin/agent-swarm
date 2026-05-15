from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import shutil


class ArtifactBusError(ValueError):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


@dataclass(slots=True)
class CollectedWorkerArtifacts:
    worker_id: str
    worker_root: Path
    artifact_dir: Path
    files: dict[str, Path]


class ArtifactBus:
    def __init__(self, *, repo_path: Path, root: Path) -> None:
        self._repo_path = repo_path
        self._root = root

    @property
    def root(self) -> Path:
        return self._root

    def prepare_layout(self) -> None:
        self._ensure_git_exclude_rule(".artifacts/")
        self._mkdir_checked(self._root)
        self._mkdir_checked(self._root / "workers")
        self._mkdir_checked(self._root / "reactor")
        self._mkdir_checked(self._root / "supervisor")

    def collect_worker_artifacts(
        self,
        *,
        worker_id: str,
        worker_root: Path,
        required_files: tuple[str, ...],
    ) -> CollectedWorkerArtifacts:
        self.prepare_layout()
        artifact_dir = self._secure_child(self._root / "workers", worker_id)
        if artifact_dir.exists():
            existing = sorted(path.name for path in artifact_dir.iterdir())
            if existing:
                raise ArtifactBusError(
                    "ARTIFACT_TARGET_CONFLICT",
                    f"Artifact directory already contains files for worker {worker_id}: {', '.join(existing)}",
                )
        self._mkdir_checked(artifact_dir)

        source_root = worker_root.resolve()
        collected: dict[str, Path] = {}
        for filename in required_files:
            source_path = self._secure_source_file(source_root=source_root, filename=filename)
            target_path = self._secure_child(artifact_dir, filename)
            if target_path.exists():
                raise ArtifactBusError(
                    "ARTIFACT_TARGET_CONFLICT",
                    f"Artifact target already exists and cannot be overwritten: {target_path}",
                )
            shutil.copy2(source_path, target_path)
            collected[filename] = target_path
        return CollectedWorkerArtifacts(
            worker_id=worker_id,
            worker_root=source_root,
            artifact_dir=artifact_dir,
            files=collected,
        )

    def _secure_source_file(self, *, source_root: Path, filename: str) -> Path:
        if not filename or Path(filename).name != filename:
            raise ArtifactBusError("ARTIFACT_PATH_INVALID", f"Artifact filename is invalid: {filename!r}")
        source_path = source_root / filename
        if not source_path.exists():
            raise ArtifactBusError("ARTIFACT_MISSING", f"Required artifact is missing: {filename}")
        if source_path.is_symlink():
            raise ArtifactBusError("ARTIFACT_PATH_INVALID", f"Symlink artifact is not allowed: {source_path}")
        try:
            resolved = source_path.resolve(strict=True)
        except FileNotFoundError as exc:
            raise ArtifactBusError("ARTIFACT_MISSING", f"Required artifact is missing: {filename}") from exc
        if not resolved.is_file():
            raise ArtifactBusError("ARTIFACT_PATH_INVALID", f"Artifact path is not a file: {source_path}")
        if source_root not in resolved.parents:
            raise ArtifactBusError("ARTIFACT_PATH_INVALID", f"Artifact path escaped worker root: {source_path}")
        return resolved

    def _secure_child(self, base: Path, relative_name: str) -> Path:
        if not relative_name:
            raise ArtifactBusError("ARTIFACT_PATH_INVALID", "Artifact path segment must not be empty.")
        relative = Path(relative_name)
        if relative.is_absolute() or any(part in {"..", "."} for part in relative.parts) or len(relative.parts) != 1:
            raise ArtifactBusError("ARTIFACT_PATH_INVALID", f"Artifact path segment is invalid: {relative_name!r}")
        base_resolved = base.resolve()
        candidate = base / relative_name
        candidate_parent = candidate.parent
        self._assert_no_symlink_chain(base_resolved, candidate_parent)
        candidate_resolved = candidate.resolve(strict=False)
        if candidate_parent.resolve() not in {base_resolved, *base_resolved.parents} and base_resolved not in candidate_parent.resolve().parents:
            raise ArtifactBusError("ARTIFACT_PATH_INVALID", f"Artifact path escaped artifact root: {candidate}")
        if base_resolved != candidate_parent.resolve() and base_resolved not in candidate_parent.resolve().parents:
            raise ArtifactBusError("ARTIFACT_PATH_INVALID", f"Artifact path escaped artifact root: {candidate}")
        if base_resolved != candidate_resolved.parent.resolve():
            raise ArtifactBusError("ARTIFACT_PATH_INVALID", f"Artifact path escaped artifact root: {candidate}")
        return candidate

    def _mkdir_checked(self, path: Path) -> None:
        if path.exists() and path.is_symlink():
            raise ArtifactBusError("ARTIFACT_PATH_INVALID", f"Symlink directory is not allowed: {path}")
        path.mkdir(parents=True, exist_ok=True)

    def _assert_no_symlink_chain(self, base_resolved: Path, path: Path) -> None:
        try:
            relative_parts = path.resolve(strict=False).relative_to(base_resolved).parts
        except ValueError as exc:
            raise ArtifactBusError("ARTIFACT_PATH_INVALID", f"Artifact path escaped artifact root: {path}") from exc
        current = base_resolved
        for part in relative_parts:
            current = current / part
            if current.exists() and current.is_symlink():
                raise ArtifactBusError("ARTIFACT_PATH_INVALID", f"Symlink directory is not allowed: {current}")

    def _ensure_git_exclude_rule(self, rule: str) -> None:
        exclude_path = self._repo_path / ".git" / "info" / "exclude"
        exclude_path.parent.mkdir(parents=True, exist_ok=True)
        if not exclude_path.exists():
            exclude_path.write_text("", encoding="utf-8")
        lines = exclude_path.read_text(encoding="utf-8").splitlines()
        if rule not in lines:
            content = "\n".join(lines + [rule]).lstrip("\n")
            exclude_path.write_text(content + "\n", encoding="utf-8")
