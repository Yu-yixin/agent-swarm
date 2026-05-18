from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
from typing import Sequence


REPO_ROOT = Path(__file__).resolve().parents[1]
SRC_ROOT = REPO_ROOT / "src"
if str(SRC_ROOT) not in sys.path:
    sys.path.insert(0, str(SRC_ROOT))

from swarm_orchestrator.cognition_fill import (
    CognitionFillError,
    GRAPH_DELTA_REPORT_PATH,
    GRAPH_REGRESSION_SNAPSHOT_PATH,
    REFERENCE_GRAPH_SNAPSHOT_PATH,
    check_graph_regression,
)


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Run graph regression checks for the cognition graph.")
    parser.add_argument("--repo-root", type=Path, default=REPO_ROOT, help="Repository root path.")
    parser.add_argument(
        "--baseline-snapshot",
        type=Path,
        default=None,
        help="Optional baseline snapshot path. Defaults to reports/cognition/reference_graph_snapshot.json.",
    )
    parser.add_argument(
        "--fail-on-regression",
        action="store_true",
        help="Preserved for CLI compatibility; graph regressions already fail by default.",
    )
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> int:
    args = parse_args(argv)
    repo_root = args.repo_root.resolve()
    baseline_snapshot = _load_baseline(repo_root, args.baseline_snapshot)
    try:
        payload = check_graph_regression(repo_root, baseline_snapshot=baseline_snapshot)
    except CognitionFillError:
        print(repo_root / GRAPH_REGRESSION_SNAPSHOT_PATH)
        print(repo_root / GRAPH_DELTA_REPORT_PATH)
        return 1
    print(repo_root / GRAPH_REGRESSION_SNAPSHOT_PATH)
    print(repo_root / GRAPH_DELTA_REPORT_PATH)
    return 0 if all(bool(value) for value in payload["verification"].values()) else 1


def _load_baseline(repo_root: Path, baseline_snapshot: Path | None) -> dict | None:
    path = baseline_snapshot or (repo_root / REFERENCE_GRAPH_SNAPSHOT_PATH)
    resolved = path if path.is_absolute() else (repo_root / path)
    if not resolved.exists():
        return None
    return json.loads(resolved.read_text(encoding="utf-8"))


if __name__ == "__main__":
    raise SystemExit(main())
