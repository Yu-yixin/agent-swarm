from __future__ import annotations

import json
from pathlib import Path

from .models import OrchestrationSpec, WorkerTask


def load_spec_file(
    path: Path,
    *,
    dry_run: bool | None = None,
    output_root: Path | None = None,
    allow_dirty_repo: bool | None = None,
    skip_repo_checks: bool | None = None,
    max_parallel_workers: int | None = None,
) -> OrchestrationSpec:
    payload = json.loads(path.read_text(encoding="utf-8"))
    workers = tuple(
        WorkerTask(
            task_id=item["task_id"],
            title=item.get("title", item["task_id"]),
            prompt=item["prompt"],
            target_paths=tuple(item.get("target_paths", [])),
            validation_commands=tuple(item.get("validation_commands", [])),
            depends_on=tuple(item.get("depends_on", [])),
            adapter=item.get("adapter", "codex"),
            metadata=dict(item.get("metadata", {})),
        )
        for item in payload["workers"]
    )
    return OrchestrationSpec(
        run_id=payload["run_id"],
        repo_path=Path(payload["repo_path"]).resolve(),
        base_branch=payload["base_branch"],
        workers=workers,
        dry_run=payload.get("dry_run", False) if dry_run is None else dry_run,
        max_parallel_workers=payload.get("max_parallel_workers", 1)
        if max_parallel_workers is None
        else max_parallel_workers,
        output_root=Path(payload.get("output_root", ".swarm-runs")).resolve()
        if output_root is None
        else output_root.resolve(),
        allow_dirty_repo=payload.get("allow_dirty_repo", False)
        if allow_dirty_repo is None
        else allow_dirty_repo,
        skip_repo_checks=payload.get("skip_repo_checks", False)
        if skip_repo_checks is None
        else skip_repo_checks,
    )
