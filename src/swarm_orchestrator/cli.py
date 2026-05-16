from __future__ import annotations

import argparse
from pathlib import Path
import sys

from .config import load_spec_file
from .orchestrator import SwarmOrchestrator
from .review_gate import run_dry_run_planner
from .runtime import PlannerExecutorRunner, TaskSplitPlanner, write_task_split_plan
from .runtime.yamlish import dump_yaml


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Swarm orchestration foundation CLI.")
    subparsers = parser.add_subparsers(dest="command", required=True)

    run_parser = subparsers.add_parser("run", help="Execute an orchestration spec.")
    run_parser.add_argument("--spec", type=Path, help="Path to JSON orchestration spec.")
    run_parser.add_argument("--request", type=Path, help="Path to YAML product request for planner dry runs.")
    run_parser.add_argument("--dry-run", action="store_true", help="Plan the run without mutating the target repo.")
    run_parser.add_argument(
        "--dry-run-planner",
        action="store_true",
        help="Generate planner artifacts and stop at the human review gate.",
    )
    run_parser.add_argument("--allow-dirty-repo", action="store_true", help="Skip clean working tree enforcement.")
    run_parser.add_argument("--skip-repo-checks", action="store_true", help="Skip git repo validation entirely.")
    run_parser.add_argument("--output-root", type=Path, help="Artifact root override.")
    run_parser.add_argument("--run-id", help="Optional run id override for dry-run planner mode.")
    run_parser.add_argument(
        "--max-parallel-workers",
        type=int,
        help="Override the spec's worker concurrency.",
    )

    task_split_parser = subparsers.add_parser("task-split-plan", help="Generate a deterministic task split plan.")
    task_split_parser.add_argument("--input", required=True, type=Path, help="Path to YAML task split input.")
    task_split_parser.add_argument("--output", type=Path, help="Path to YAML task split output.")

    planner_executor_parser = subparsers.add_parser(
        "planner-executor-run",
        help="Generate a validated split plan and execute it with the serial subtask executor.",
    )
    planner_executor_parser.add_argument("--input", required=True, type=Path, help="Path to YAML task split input.")
    planner_executor_parser.add_argument("--repo", required=True, type=Path, help="Target git repo for execution.")
    planner_executor_parser.add_argument("--base-branch", required=True, help="Base branch used for worktree execution.")
    planner_executor_parser.add_argument("--run-id", required=True, help="Deterministic run identifier.")
    planner_executor_parser.add_argument("--output-root", required=True, type=Path, help="Run output root directory.")
    planner_executor_parser.add_argument(
        "--artifact-root",
        required=True,
        type=Path,
        help="Supervisor artifact root directory.",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.command == "run":
        if args.dry_run_planner:
            if args.spec:
                parser.error("--spec cannot be combined with --dry-run-planner.")
            if not args.request:
                parser.error("--request is required when --dry-run-planner is set.")
            result = run_dry_run_planner(
                request_path=args.request.resolve(),
                repo_path=Path.cwd().resolve(),
                output_root=args.output_root.resolve() if args.output_root else (Path.cwd() / ".swarm-runs").resolve(),
                run_id=args.run_id,
            )
            print(f"run_id={result.run_id}")
            print(f"planner_plan={result.planner_plan_path}")
            print(f"planner_score={result.planner_score_path}")
            print(f"review_required={result.review_required_path}")
            print(f"verdict={result.verdict}")
            print("human_review_required=true")
            print(f"workers_started={str(result.workers_started).lower()}")
            return 0 if result.verdict in {"ACCEPT", "REVISE"} else 1

        if not args.spec:
            parser.error("--spec is required unless --dry-run-planner is set.")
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

    if args.command == "planner-executor-run":
        runner = PlannerExecutorRunner()
        result = runner.run_from_file(
            input_path=args.input.resolve(),
            repo_path=args.repo.resolve(),
            base_branch=args.base_branch,
            run_id=args.run_id,
            output_root=args.output_root.resolve(),
            artifact_root=args.artifact_root.resolve(),
        )
        print(f"status={result.status}")
        print(f"task_id={result.task_id}")
        print(f"high_level_task={result.high_level_task_path}")
        print(f"split_plan={result.split_plan_path}")
        print(f"trace={result.trace_path}")
        print(f"final_gate={result.final_gate_path}")
        return 0 if result.status == "ACCEPT" else 1

    parser.print_help()
    return 1


if __name__ == "__main__":
    sys.exit(main())
