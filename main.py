"""CLI entry point for the ticket-driven QA agent."""
from __future__ import annotations

import argparse
from pathlib import Path

from qa_agent.intake import ConfigError, collect_run_config, load_run_config
from qa_agent.orchestrator import run_exploration, run_pipeline, run_resume


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Ticket-driven Playwright QA agent")
    parser.add_argument("--workspace", default="./qa_workspace", help="Test workspace directory")
    parser.add_argument("--servers", default="servers.yaml", help="YAML server registry")
    parser.add_argument("--headed", action="store_true", help="Use visible Chromium")
    parser.add_argument("--max-agents", type=int, default=3, help="Maximum temporary-test workers")
    parser.add_argument("--model", help="Optional Claude model override")
    parser.add_argument("--yes", action="store_true", help="Skip plan approval")
    parser.add_argument("--config", type=Path, help="Non-interactive YAML configuration")
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--plan-only", action="store_true", help="Explore and write plan artifacts, then stop")
    modes.add_argument("--continue", dest="continue_run", metavar="RUN_ID", help="Resume an approved run")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    if args.max_agents < 1:
        raise SystemExit("--max-agents must be at least 1")
    if (args.plan_only or args.continue_run) and not args.config:
        print("error: --plan-only and --continue require --config qa.yaml")
        return 2
    try:
        if args.config:
            config = load_run_config(args.config, Path(args.servers), workspace=Path(args.workspace),
                                     model=args.model, run_id=args.continue_run)
        else:
            config = collect_run_config(
                workspace=Path(args.workspace), servers_path=Path(args.servers), headed=args.headed,
                max_agents=args.max_agents, model=args.model, assume_yes=args.yes,
            )
    except ConfigError as exc:
        print(f"error: {exc}")
        return 2
    if args.plan_only:
        code = run_exploration(config)
        print(f"run_id: {config.run_id}")
        print(f"PLAN.md: {config.run_dir / 'PLAN.md'}")
        print(f"testcases.json: {config.run_dir / 'testcases.json'}")
        return code
    if args.continue_run:
        code = run_resume(config)
        print(config.run_dir / "REPORT.md")
        return code
    return run_pipeline(config)


if __name__ == "__main__":
    raise SystemExit(main())
