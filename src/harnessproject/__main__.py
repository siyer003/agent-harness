"""CLI entry point for the harness."""

from __future__ import annotations

import argparse
import sys

from .agent import Agent
from .config import Config
from .task import TaskSpec
from .trace import TraceLogger


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="harness",
        description="Run an LLM agent against a codebase task spec.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    run = sub.add_parser("run", help="Run a task spec.")
    run.add_argument("spec", help="Path to the YAML task spec file.")
    run.add_argument("--target", help="Override target directory from the spec.")
    run.add_argument(
        "--model", default=None, help="LLM model name (e.g. qwen/qwen-2.5-coder-7b-instruct)."
    )
    run.add_argument("--base-url", default=None, help="OpenAI-compatible API base URL.")
    run.add_argument("--api-key", default=None, help="API key for the LLM provider.")
    run.add_argument(
        "--max-iterations", type=int, default=None, help="Override max agent iterations."
    )
    run.add_argument("--trace", default=None, help="Path to the JSONL trace file.")
    run.add_argument("--verbose", action="store_true", help="Print full conversation.")

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.command == "run":
        return _run(args)

    parser.print_help()
    return 0


def _run(args: argparse.Namespace) -> int:
    # Load task spec
    spec = TaskSpec.from_file(args.spec)

    # Build config from env + CLI overrides
    config = Config.from_env(
        model=args.model,
        base_url=args.base_url,
        api_key=args.api_key,
        max_iterations=args.max_iterations or spec.max_iterations,
        target_dir=args.target or spec.resolved_target_dir(),
        trace_path=args.trace,
        verbose=args.verbose,
    )

    # Resolve trace file
    trace_path = config.trace_file_path(spec.name)
    print(f"[harness] Task: {spec.name}")
    print(f"[harness] Target: {config.target_dir}")
    print(f"[harness] Model:  {config.model}")
    print(f"[harness] Trace:  {trace_path}")

    with TraceLogger(trace_path) as trace:
        trace.log("harness_start", task_name=spec.name, target_dir=config.target_dir,
                  model=config.model, base_url=config.base_url,
                  max_iterations=config.max_iterations)

        agent = Agent(config, spec, trace)
        result = agent.run()

        if result:
            print("\n✅ STATUS: success")
            return 0
        else:
            print("\n❌ STATUS: failure")
            return 1


if __name__ == "__main__":
    sys.exit(main())
