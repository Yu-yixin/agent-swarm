from __future__ import annotations

import argparse
from pathlib import Path
import sys


REPO_ROOT = Path(__file__).resolve().parents[1]
SRC_ROOT = REPO_ROOT / "src"
if str(SRC_ROOT) not in sys.path:
    sys.path.insert(0, str(SRC_ROOT))

from swarm_orchestrator.cognition_planner import write_batch_output, write_priority_output


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Write cognition note batches for planner v1.")
    parser.add_argument("--repo-root", type=Path, default=REPO_ROOT)
    args = parser.parse_args(argv)

    repo_root = args.repo_root.resolve()
    write_priority_output(repo_root)
    output_path = write_batch_output(repo_root)
    print(output_path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
