from __future__ import annotations

import os
from pathlib import Path
import subprocess
from typing import Iterable

from .models import Credential


def exec_pytest(*, workspace: Path, paths: Iterable[str], base_url: str, users: list[Credential],
                evidence_dir: Path, headed: bool = False, timeout: int = 900) -> dict:
    """Run pytest once, retaining only paths and truncated output in the response."""
    evidence_dir.mkdir(parents=True, exist_ok=True)
    junit = evidence_dir / "junit.xml"
    command = ["pytest", *paths, f"--base-url={base_url}", f"--junitxml={junit}",
               "--screenshot=only-on-failure", "--tracing=retain-on-failure", "-p", "no:cacheprovider"]
    if headed:
        command.append("--headed")
    environment = os.environ.copy()
    import json
    environment["QA_USERS_JSON"] = json.dumps([{"label": u.label, "username": u.username, "password": u.password, "role": u.role} for u in users])
    environment["QA_EVIDENCE_DIR"] = str(evidence_dir)
    try:
        completed = subprocess.run(command, cwd=workspace, text=True, capture_output=True,
                                   timeout=timeout, env=environment, check=False)
        code, output = completed.returncode, (completed.stdout + "\n" + completed.stderr)
    except subprocess.TimeoutExpired as exc:
        code, output = 124, (exc.stdout or "") + "\npytest timed out after 900 seconds"
    artifacts = [str(path.relative_to(workspace)) for path in evidence_dir.rglob("*") if path.suffix in {".png", ".html", ".zip", ".xml"}]
    return {"exit_code": code, "output": output[-3500:], "artifacts": artifacts, "command": command}
