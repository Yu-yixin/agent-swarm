from __future__ import annotations

import argparse
from pathlib import Path
import sys

from .config import load_spec_file
from .orchestrator import SwarmOrchestrator
from .runtime import TaskSplitPlanner, write_task_split_plan
from .runtime.yamlish import dump_yaml


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Swarm orchestration foundation CLI.")
    subparsers = parser.add_subparsers(dest="command", required=True)

    run_parser = subparsers.add_parser("run", help="Execute an orchestration spec.")
    run_parser.add_argument("--spec", required=True, type=Path, help="Path to JSON orchestration spec.")
    run_parser.add_argument("--dry-run", action="store_true", help="Plan the run without mutating the target repo.")
    run_parser.add_argument("--allow-dirty-repo", action="store_true", help="Skip clean working tree enforcement.")
    run_parser.add_argument("--skip-repo-checks", action="store_true", help="Skip git repo validation entirely.")
    run_parser.add_argument("--output-root", type=Path, help="Artifact root override.")
    run_parser.add_argument(
        "--max-parallel-workers",
        type=int,
        help="Override the spec's worker concurrency.",
    )

    task_split_parser = subparsers.add_parser("task-split-plan", help="Generate a deterministic task split plan.")
    task_split_parser.add_argument("--input", required=True, type=Path, help="Path to YAML task split input.")
    task_split_parser.add_argument("--output", type=Path, help="Path to YAML task split output.")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.command == "run":
        spec = load_spec_file(
            args.spec.resolve(),
            dry_run=True if args.dry_run else None,
            output_root=args.output_root.resolve() if args.output_root else None,
            allow_dirty_repo=True if args.allow_dirty_repo else None,
            skip_repo_checks=True if args.skip_repo_checks else None,
            max_parallel_workers=args.max_parallel_workers,
        )
        orchestrator = SwarmOrchestrator()
        result = orchestrator.run(spec)
        print(f"run_id={result.spec.run_id}")
        print(f"succeeded={str(result.succeeded).lower()}")
        print(f"manifest={result.manifest_path}")
        print(f"events={result.event_log_path}")
        for worker_id, worker in sorted(result.workers.items()):
            print(f"{worker_id}: {worker.state.value}")
        return 0 if result.succeeded else 1

    if args.command == "task-split-plan":
        planner = TaskSplitPlanner()
        plan = planner.plan_from_file(args.input.resolve())
        if args.output:
            write_task_split_plan(args.output.resolve(), plan)
            print(f"plan={args.output.resolve()}")
        else:
            print(dump_yaml(plan.as_mapping()), end="")
        return 0

    parser.print_help()
    return 1


if __name__ == "__main__":
    sys.exit(main())
