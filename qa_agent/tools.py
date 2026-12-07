from __future__ import annotations

import asyncio
import json
from pathlib import Path

from .models import RunConfig
from .pytest_runner import exec_pytest

_human_lock = asyncio.Lock()


async def ask_human(question: str, secret: bool = False) -> str:
    """Ask a serialised terminal question; callers must never log its reply if secret."""
    async with _human_lock:
        import getpass
        return getpass.getpass(f"{question}: ") if secret else input(f"{question}: ")


def record_result(results_dir: Path, pass_name: str, worker: str, payload: dict) -> None:
    if payload.get("status") not in {"PASS", "FAIL", "BLOCKED"}:
        raise ValueError("status must be PASS, FAIL, or BLOCKED")
    required = {"id", "actual", "steps_log", "test_file", "category"}
    missing = required - set(payload)
    if missing:
        raise ValueError(f"missing result fields: {', '.join(sorted(missing))}")
    results_dir.mkdir(parents=True, exist_ok=True)
    target = results_dir / f"{pass_name}_{worker}.json"
    records = json.loads(target.read_text(encoding="utf-8")) if target.exists() else []
    records = [record for record in records if record.get("id") != payload["id"]] + [payload]
    target.write_text(json.dumps(records, indent=2), encoding="utf-8")


def run_tests(config: RunConfig, worker: str, pass_name: str, path: str, base_url: str) -> dict:
    root = (config.workspace / "tests" / "_tmp" / config.run_id / worker).resolve()
    candidate = (config.workspace / path).resolve()
    if root not in candidate.parents or candidate.suffix != ".py":
        raise ValueError("Test path must be a Python file inside the worker's temporary folder")
    return exec_pytest(workspace=config.workspace, paths=[str(candidate.relative_to(config.workspace))], base_url=base_url,
                       users=config.users, evidence_dir=config.run_dir / "evidence" / pass_name / worker,
                       headed=config.headed)
