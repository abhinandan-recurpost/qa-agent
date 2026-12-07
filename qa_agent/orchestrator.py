from __future__ import annotations

import asyncio
import json
from pathlib import Path
import shutil
from typing import Any

from .conventions import CATEGORIES, case_sort_key
from .models import RunConfig
from .pytest_runner import exec_pytest
from .runner import run_agent, sdk_available
from .scaffold import ensure_workspace


PLAN_TEMPLATE = """# QA Plan — {ticket}

## Ticket understanding

## App understanding

## Environments & users

## Manual test strategy

## Coverage by category

| Category | Coverage | Cases |
| --- | --- | --- |
| Happy path | | |
| Validation | | |
| Accessibility & UX | | |

## Test case table

| ID | Title | Category | Priority |
| --- | --- | --- | --- |

## Test data plan

## Related existing regression tests

## Flows & locators cheat sheet

## Post-run plan

## Needs human design review

## Risks & assumptions
"""


def _write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


def _read_json(path: Path, default: Any) -> Any:
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else default


def _log(config: RunConfig, name: str, content: str) -> None:
    logs = config.run_dir / "logs"
    logs.mkdir(parents=True, exist_ok=True)
    (logs / f"{name}.log").write_text(content, encoding="utf-8")


def _validate_cases(config: RunConfig, cases_doc: dict) -> None:
    ticket = cases_doc.get("ticket", {})
    cases = cases_doc.get("cases", [])
    if ticket.get("type") not in {"bug", "feature"}:
        raise ValueError("testcases.json ticket.type must be bug or feature")
    if not cases:
        raise ValueError("testcases.json must contain at least one case")
    ids = [case.get("id") for case in cases]
    if len(ids) != len(set(ids)) or not all(ids):
        raise ValueError("Case IDs must be present and unique")
    if ticket["type"] == "feature":
        missing = set(CATEGORIES) - {case.get("category") for case in cases}
        if missing:
            raise ValueError(f"Feature plan is missing required categories: {', '.join(sorted(missing))}")
    for case in cases:
        if case.get("category") not in CATEGORIES or case.get("priority") not in {"P0", "P1", "P2"}:
            raise ValueError(f"Invalid category or priority in {case.get('id')}")


def _approval(config: RunConfig, plan: Path, cases: Path) -> None:
    print(f"\nPlan: {plan}\nCases: {cases}")
    if config.assume_yes:
        return
    response = input("Edit these files if needed, then proceed? [Y/n]: ").strip().lower()
    if response not in {"", "y", "yes"}:
        raise SystemExit("Stopped before manual testing")


def _run_related_regressions(config: RunConfig) -> dict:
    related = _read_json(config.run_dir / "related_regression.json", {"related": []}).get("related", [])
    if not related:
        return {"exit_code": 0, "output": "No related regression tests selected.", "artifacts": []}
    ids = [item["test_id"] for item in related if item.get("test_id")]
    return exec_pytest(workspace=config.workspace, paths=ids, base_url=config.verify_server.url, users=config.users,
                       evidence_dir=config.run_dir / "evidence" / "related_regression", headed=config.headed)


def _results(config: RunConfig) -> list[dict]:
    output: list[dict] = []
    for file in (config.run_dir / "results").glob("*.json"):
        output.extend(_read_json(file, []))
    return output


def _write_report(config: RunConfig, cases_doc: dict, reason: str = "") -> None:
    results = {item["id"]: item for item in _results(config) if item.get("id")}
    lines = [f"# {config.case_prefix} - QA Report - {cases_doc.get('ticket', {}).get('feature', 'Unspecified feature')}",
             "", "## Executive summary and VERDICT", "", reason or "INCONCLUSIVE — testing did not complete.", "",
             "## Environments and users", "", f"- Verify: {config.verify_server.name} ({config.verify_server.url})",
             f"- Browser: {'headed' if config.headed else 'headless'}", f"- Users: {', '.join(user.label for user in config.users)}", "",
             "## Coverage and results by priority category", ""]
    for category in CATEGORIES:
        lines += [f"### {category}", "", "| ID | Title | Priority | Result |", "| --- | --- | --- | --- |"]
        for case in sorted((c for c in cases_doc.get("cases", []) if c.get("category") == category), key=case_sort_key):
            lines.append(f"| {case['id']} | {case.get('title', '')} | {case.get('priority', '')} | {results.get(case['id'], {}).get('status', 'NOT RECORDED')} |")
        lines.append("")
    lines += ["## Bug reports", "", "See result records for evidence and reproducible steps.", "", "## Related existing regression tests", "", "See `related_regression.json` and pytest logs.", "", "## Regression automation", "", "See `automation.json` for promoted and deleted tests.", "", "## Needs human design review", "", "Subjective visual design is not automatically assessed.", "", "## Blocked / not covered / recommendations", "", "Review any BLOCKED or NOT RECORDED cases before release."]
    (config.run_dir / "REPORT.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def _prepare_run(config: RunConfig) -> tuple[Path, Path]:
    ensure_workspace(config.workspace)
    config.run_dir.mkdir(parents=True, exist_ok=True)
    _write_json(config.run_dir / "config.public.json", config.public_dict())
    plan, case_file = config.run_dir / "PLAN.md", config.run_dir / "testcases.json"
    if not plan.exists():
        plan.write_text(PLAN_TEMPLATE.format(ticket=config.ticket_ref), encoding="utf-8")
    if not case_file.exists():
        _write_json(case_file, {"ticket": {"type": "bug" if config.ticket_type == "bug" else "feature", "summary": config.ticket_text, "feature": "", "case_prefix": config.case_prefix, "severity_guess": "S3"}, "cases": []})
    return plan, case_file


def run_exploration(config: RunConfig) -> int:
    """Run only the exploration phase; its files can then be reviewed/edited."""
    plan, case_file = _prepare_run(config)
    if not sdk_available():
        _log(config, "pipeline", "Plan scaffolding created. Claude Agent SDK/API key unavailable; no test was run.")
        print(f"Created planning artifacts in {config.run_dir}. Install requirements and set ANTHROPIC_API_KEY to run exploration.")
        return 2
    try:
        asyncio.run(run_agent("explorer", config, f"Create and complete {plan} and {case_file}.", ["Read", "Write", "Edit", "Glob", "Grep", "mcp__playwright__*"]))
        return 0
    except Exception as exc:
        _log(config, "explorer", f"{type(exc).__name__}: {exc}")
        print(f"Explore phase stopped; inspect {config.run_dir / 'logs'}")
        return 1


def run_resume(config: RunConfig) -> int:
    """Resume an approved plan from phase 2 onward."""
    plan, case_file = config.run_dir / "PLAN.md", config.run_dir / "testcases.json"
    if not plan.exists() or not case_file.exists():
        print(f"Missing approved plan files in {config.run_dir}; run --plan-only first.")
        return 2
    if not sdk_available():
        _log(config, "pipeline", "Resume requested but Claude Agent SDK/API key unavailable; no test was run.")
        _write_report(config, _read_json(case_file, {"ticket": {}, "cases": []}), "INCONCLUSIVE — agent SDK/API key unavailable.")
        return 2
    try:
        cases_doc = _read_json(case_file, {})
        _validate_cases(config, cases_doc)
        asyncio.run(run_agent("selector", config, f"Read {config.workspace / 'tests/regression/index.json'} and write {config.run_dir / 'related_regression.json'}.", ["Read", "Write", "Glob", "Grep"]))
        related = _run_related_regressions(config)
        _write_json(config.run_dir / "pytest" / "related_regression.json", related)
        # Worker execution is intentionally delegated only after the approved plan exists.
        asyncio.run(run_agent("worker", config, f"Execute approved cases in {case_file}; write temp tests under tests/_tmp/{config.run_id}/ and results under {config.run_dir / 'results'}.", ["Read", "Write", "Edit", "Glob", "Grep", "mcp__runner__run_tests", "mcp__results__record_result", "mcp__human__ask_human"]))
        asyncio.run(run_agent("automator", config, f"Promote eligible tests and write {config.run_dir / 'automation.json'}.", ["Read", "Write", "Edit", "Glob", "Grep"]))
        shutil.rmtree(config.workspace / "tests" / "_tmp" / config.run_id, ignore_errors=True)
        _write_report(config, cases_doc, "Testing completed; see category results below.")
        asyncio.run(run_agent("reporter", config, f"Improve {config.run_dir / 'REPORT.md'} using only the generated artifacts.", ["Read", "Write", "Edit", "Glob", "Grep"]))
        return 0
    except Exception as exc:
        _log(config, "pipeline", f"{type(exc).__name__}: {exc}")
        cases_doc = _read_json(case_file, {"ticket": {}, "cases": []})
        _write_report(config, cases_doc, f"INCONCLUSIVE — pipeline stopped: {type(exc).__name__}.")
        print(f"Pipeline stopped; inspect {config.run_dir / 'logs'} and REPORT.md")
        return 1


def run_pipeline(config: RunConfig) -> int:
    """Interactive full pipeline: explore, operator approval, then resume."""
    code = run_exploration(config)
    if code:
        return code
    _approval(config, config.run_dir / "PLAN.md", config.run_dir / "testcases.json")
    return run_resume(config)
