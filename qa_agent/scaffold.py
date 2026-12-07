from __future__ import annotations

from pathlib import Path
import json

NAMING = """# QA naming conventions\n\nCase IDs use `<TICKET>-<HP|VAL|AUX>-<NNN>`. Keep permanent tests in
`tests/regression/<feature>/`; never import from `tests/_tmp/`. Test data is realistic,
credentials come only from `qa_users`, and created data starts with `qa-agent-`.\n"""
CONFTEST = '''import json\nimport os\nfrom pathlib import Path\nimport pytest\n\n@pytest.fixture\ndef qa_users():\n    return json.loads(os.environ.get("QA_USERS_JSON", "[]"))\n\n@pytest.fixture\ndef make_user_page(browser, browser_context_args, qa_users):\n    contexts = []\n    def make(label):\n        context = browser.new_context(**browser_context_args)\n        contexts.append(context)\n        return context.new_page()\n    yield make\n    for context in contexts:\n        context.close()\n\n@pytest.hookimpl(hookwrapper=True)\ndef pytest_runtest_makereport(item, call):\n    outcome = yield\n    report = outcome.get_result()\n    if report.when == "call" and report.failed:\n        page = item.funcargs.get("page")\n        directory = os.getenv("QA_EVIDENCE_DIR")\n        if page and directory:\n            Path(directory).mkdir(parents=True, exist_ok=True)\n            Path(directory, f"{item.name}_failure.html").write_text(page.content(), encoding="utf-8")\n''' 


def ensure_workspace(workspace: Path) -> None:
    for path in (workspace / "tests/pages", workspace / "tests/utils", workspace / "tests/test_data",
                 workspace / "tests/_tmp", workspace / "tests/regression", workspace / "qa_runs"):
        path.mkdir(parents=True, exist_ok=True)
    files = {
        workspace / "tests/__init__.py": "",
        workspace / "tests/pages/__init__.py": "",
        workspace / "tests/utils/__init__.py": "",
        workspace / "tests/conftest.py": CONFTEST,
        workspace / "tests/NAMING_CONVENTIONS.md": NAMING,
        workspace / "tests/regression/index.json": json.dumps({"tests": []}, indent=2) + "\n",
        workspace / "tests/utils/evidence.py": "def save_screenshot(page, path):\n    page.screenshot(path=str(path), full_page=True)\n",
        workspace / "tests/utils/a11y.py": "VIEWPORTS = [(375, 667), (768, 1024), (1440, 900)]\n\ndef assert_no_horizontal_overflow(page):\n    assert page.evaluate('document.documentElement.scrollWidth <= window.innerWidth')\n",
        workspace / "tests/utils/helpers.py": "def qa_name(ticket, purpose, unique):\n    return f'qa-agent-{ticket}-{purpose}-{unique}'\n",
    }
    for path, content in files.items():
        if not path.exists():
            path.write_text(content, encoding="utf-8")
