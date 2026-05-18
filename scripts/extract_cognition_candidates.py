from __future__ import annotations

import argparse
from pathlib import Path
import sys
from typing import Sequence


REPO_ROOT = Path(__file__).resolve().parents[1]
SRC_ROOT = REPO_ROOT / "src"
if str(SRC_ROOT) not in sys.path:
    sys.path.insert(0, str(SRC_ROOT))

from swarm_orchestrator.cognition_planner import write_candidate_outputs


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Write candidate cognition concepts and a reference graph snapshot.")
    parser.add_argument(
        "--repo-root",
        type=Path,
        default=REPO_ROOT,
        help="Repository root containing agent-swarm-cognition/ and reports/cognition/.",
    )
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> int:
    args = parse_args(argv)
    yaml_path, snapshot_path = write_candidate_outputs(args.repo_root.resolve())
    print(f"candidate_concepts: {yaml_path}")
    print(f"reference_graph_snapshot: {snapshot_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
