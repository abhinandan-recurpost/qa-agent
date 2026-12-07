# QA Agent

Ticket-driven QA automation using temporary `pytest-playwright` tests. It plans first, asks
for approval, keeps credentials in memory/environment variables only, and promotes stable tests
to a regression suite.

## Setup

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
playwright install chromium
$env:ANTHROPIC_API_KEY = "..."
python main.py
```

Copy `servers.example.yaml` to `servers.yaml` and add approved environments. The default workspace
is `./qa_workspace`; it contains test code and run artifacts. Run with `--headed` for a visible
browser or `--yes` to skip plan approval. Do not use real production accounts.

The initial run creates `qa_runs/<run-id>/PLAN.md` and `testcases.json` before any test can run.
Without the Claude SDK/API key it safely stops after that scaffolding step.

## Run modes

### Interactive

Run `python main.py`. It asks for ticket details, credentials with hidden password input, servers,
and confirmation. This remains the normal operator workflow.

### Non-interactive configuration

Copy `qa.example.yaml` to `qa.yaml`, set its server names to entries from `servers.yaml`, and set
the credential environment variables named by `username_env` and `password_env`. Password values
are read only from the environment and must never appear in YAML.

```powershell
$env:QA_USER1_NAME = "qa.user@example.test"
$env:QA_USER1_PASSWORD = "..."
python main.py --config qa.yaml --plan-only
```

Invalid or incomplete configuration exits with code 2 and does not prompt.

### Plan only and continue

`--plan-only` performs only exploration and writes the paths to `PLAN.md` and `testcases.json`.
Review or edit those artifacts, then resume the same run:

```powershell
python main.py --config qa.yaml --plan-only
python main.py --config qa.yaml --continue <run_id>
```

The `--continue` command starts from the approved plan, runs manual testing, regression selection,
promotion/deletion, and report generation. Its last output line is the `REPORT.md` path.
