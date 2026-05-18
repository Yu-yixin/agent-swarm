from __future__ import annotations

import argparse
from pathlib import Path
import sys
from typing import Sequence


REPO_ROOT = Path(__file__).resolve().parents[1]
SRC_ROOT = REPO_ROOT / "src"
if str(SRC_ROOT) not in sys.path:
    sys.path.insert(0, str(SRC_ROOT))

from swarm_orchestrator.cognition_fill import (
    CognitionFillError,
    LEGACY_REPLANNING_HISTORY_PATH,
    REFERENCE_GRAPH_SNAPSHOT_PATH,
    REPLANNING_HISTORY_PATH,
    check_graph_regression,
    replan_cognition_graph,
)


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Recompute cognition planner outputs and append replanning history.")
    parser.add_argument("--repo-root", type=Path, default=REPO_ROOT, help="Repository root path.")
    parser.add_argument(
        "--trigger",
        default="manual_replan",
        help="Trigger label such as batch_completed, governance_docs_changed, ontology_changed, or new_unresolved_detected.",
    )
    parser.add_argument("--executed-batch-id", help="Optional batch id associated with this replanning event.")
    parser.add_argument(
        "--planner-history",
        action="store_true",
        help="Print planner_replanning_history.yaml instead of the legacy generic history path.",
    )
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> int:
    args = parse_args(argv)
    repo_root = args.repo_root.resolve()
    try:
        check_graph_regression(repo_root, baseline_snapshot=_load_reference_baseline(repo_root))
        payload = replan_cognition_graph(
            repo_root,
            trigger=str(args.trigger),
            executed_batch_id=args.executed_batch_id,
        )
    except CognitionFillError:
        return 1
    history_path = REPLANNING_HISTORY_PATH if args.planner_history else LEGACY_REPLANNING_HISTORY_PATH
    print(repo_root / history_path)
    return 0 if all(bool(value) for value in payload["verification"].values()) else 1


def _load_reference_baseline(repo_root: Path) -> dict | None:
    path = repo_root / REFERENCE_GRAPH_SNAPSHOT_PATH
    if not path.exists():
        return None
    import json

    return json.loads(path.read_text(encoding="utf-8"))


if __name__ == "__main__":
    raise SystemExit(main())
