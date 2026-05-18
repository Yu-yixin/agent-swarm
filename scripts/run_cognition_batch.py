from __future__ import annotations

import argparse
from pathlib import Path
import sys
from typing import Sequence


REPO_ROOT = Path(__file__).resolve().parents[1]
SRC_ROOT = REPO_ROOT / "src"
if str(SRC_ROOT) not in sys.path:
    sys.path.insert(0, str(SRC_ROOT))

from swarm_orchestrator.cognition_fill import BATCH_RUN_RESULT_PATH, run_cognition_batch


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Execute planner-approved cognition note batches.")
    parser.add_argument("--repo-root", type=Path, default=REPO_ROOT, help="Repository root path.")
    parser.add_argument("--batch-id", help="Optional planner batch id to execute.")
    parser.add_argument("--all", action="store_true", help="Execute batches until the planner has no remaining batch.")
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> int:
    args = parse_args(argv)
    payload = run_cognition_batch(
        args.repo_root.resolve(),
        batch_id=args.batch_id,
        run_all=bool(args.all),
    )
    print(args.repo_root.resolve() / BATCH_RUN_RESULT_PATH)
    return 0 if payload["completed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
