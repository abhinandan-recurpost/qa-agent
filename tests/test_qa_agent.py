from pathlib import Path
import os

import yaml

import pytest

from qa_agent.models import Credential, RunConfig, Server
from qa_agent.intake import ConfigError, load_run_config
from qa_agent.orchestrator import _validate_cases
from qa_agent.scaffold import ensure_workspace
from qa_agent.tools import run_tests


def config(tmp_path: Path) -> RunConfig:
    return RunConfig("feature", "PAY-142", "ticket", [Credential("buyer", "qa@example.test", "secret", "buyer")],
                     Server("staging", "https://stage.example.test", "staging"), None, False, False, 1, tmp_path, run_id="pay-142_20261207-1200")


def test_public_config_redacts_password(tmp_path: Path):
    payload = config(tmp_path).public_dict()
    assert "secret" not in str(payload)
    assert payload["users"] == [{"label": "buyer", "username": "qa@example.test", "role": "buyer"}]


def test_workspace_scaffold_is_idempotent(tmp_path: Path):
    ensure_workspace(tmp_path)
    ensure_workspace(tmp_path)
    assert (tmp_path / "tests/regression/index.json").read_text(encoding="utf-8").strip() == '{\n  "tests": []\n}'
    assert (tmp_path / "tests/conftest.py").exists()


def test_feature_requires_all_categories(tmp_path: Path):
    document = {"ticket": {"type": "feature"}, "cases": [{"id": "PAY-HP-001", "category": "happy_path", "priority": "P0"}]}
    with pytest.raises(ValueError, match="missing required categories"):
        _validate_cases(config(tmp_path), document)


def test_runner_rejects_paths_outside_worker_temp_folder(tmp_path: Path):
    ensure_workspace(tmp_path)
    unsafe = tmp_path / "tests/regression/test_unsafe.py"
    unsafe.write_text("def test_nope(): pass\n", encoding="utf-8")
    with pytest.raises(ValueError, match="temporary folder"):
        run_tests(config(tmp_path), "worker-1", "verify", "tests/regression/test_unsafe.py", "https://stage.example.test")


def write_servers(tmp_path: Path) -> Path:
    path = tmp_path / "servers.yaml"
    path.write_text(yaml.safe_dump({"servers": [{"name": "staging", "url": "https://stage.example.test", "kind": "staging"}]}), encoding="utf-8")
    return path


def write_config(tmp_path: Path, payload: dict) -> Path:
    path = tmp_path / "qa.yaml"
    path.write_text(yaml.safe_dump(payload), encoding="utf-8")
    return path


def valid_payload() -> dict:
    return {"ticket": {"type": "feature", "ref": "PAY-142", "text": "Validate checkout"},
            "users": [{"label": "buyer", "username_env": "TEST_QA_NAME", "password_env": "TEST_QA_PASSWORD", "role": "customer"}],
            "servers": {"verify": "staging"}}


def test_config_rejects_missing_environment_variable(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.delenv("TEST_QA_NAME", raising=False)
    monkeypatch.delenv("TEST_QA_PASSWORD", raising=False)
    with pytest.raises(ConfigError, match="TEST_QA_NAME"):
        load_run_config(write_config(tmp_path, valid_payload()), write_servers(tmp_path), workspace=tmp_path)


def test_config_rejects_missing_required_field(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("TEST_QA_NAME", "qa@example.test")
    monkeypatch.setenv("TEST_QA_PASSWORD", "secret")
    payload = valid_payload()
    del payload["ticket"]["ref"]
    with pytest.raises(ConfigError, match="ticket.ref"):
        load_run_config(write_config(tmp_path, payload), write_servers(tmp_path), workspace=tmp_path)


def test_config_loads_valid_noninteractive_config(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("TEST_QA_NAME", "qa@example.test")
    monkeypatch.setenv("TEST_QA_PASSWORD", "secret")
    result = load_run_config(write_config(tmp_path, valid_payload()), write_servers(tmp_path), workspace=tmp_path)
    assert result.ticket_ref == "PAY-142"
    assert result.users[0].password == "secret"
    assert result.verify_server.name == "staging"
    assert result.headed is False
