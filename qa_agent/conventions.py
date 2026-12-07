from __future__ import annotations

CATEGORIES = ("happy_path", "validation", "accessibility_ux")
CATEGORY_CODES = {"happy_path": "HP", "validation": "VAL", "accessibility_ux": "AUX"}
CATEGORY_PRIORITIES = {"happy_path": "P0", "validation": "P1", "accessibility_ux": "P2"}
FEATURE_COVERAGE = {
    "happy_path": ["primary end-to-end flows", "persistence", "success messages"],
    "validation": ["required fields", "boundaries", "permissions", "server rejection"],
    "accessibility_ux": ["axe WCAG A/AA", "keyboard", "responsive viewports", "console errors"],
}
NAMING_RULES = """Use English. Case IDs are <TICKET>-<HP|VAL|AUX>-<NNN>. Permanent files are
tests/regression/<feature>/test_<feature>_<category>.py. Tests use pytest.mark.case_id.
Created records must begin qa-agent-<ticket>- and credentials must never be hard-coded."""


def case_sort_key(case: dict) -> tuple[int, int, str]:
    category_rank = {name: index for index, name in enumerate(CATEGORIES)}
    priority_rank = {"P0": 0, "P1": 1, "P2": 2}
    return (category_rank.get(case.get("category"), 99), priority_rank.get(case.get("priority"), 99), case.get("id", ""))
