#!/usr/bin/env python3
from __future__ import annotations

import argparse
from pathlib import Path
import sys
from typing import Sequence


REPO_ROOT = Path(__file__).resolve().parents[1]
SRC_ROOT = REPO_ROOT / "src"
if str(SRC_ROOT) not in sys.path:
    sys.path.insert(0, str(SRC_ROOT))

from swarm_orchestrator.cognition_planner import write_classification_output
from swarm_orchestrator.runtime import parse_yaml_mapping


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Write the shared cognition planner graph eligibility report.")
    parser.add_argument(
        "--repo-root",
        type=Path,
        default=REPO_ROOT,
        help="Repository root containing agent-swarm-cognition/ and reports/cognition/.",
    )
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> int:
    args = parse_args(argv)
    repo_root = args.repo_root.resolve()
    output_path = write_classification_output(repo_root)
    payload = parse_yaml_mapping(output_path.read_text(encoding="utf-8"))
    summary = payload.get("summary", {})
    print(
        "graph eligibility report written to "
        f"{output_path} "
        f"(create_note={summary.get('create_note_count', 0)}, "
        f"plain_source_reference={summary.get('plain_source_reference_count', 0)}, "
        f"ignore={summary.get('ignore_count', 0)}, "
        f"needs_human_review={summary.get('needs_human_review_count', 0)})"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
