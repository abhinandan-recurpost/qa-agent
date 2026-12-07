from __future__ import annotations

import getpass
from pathlib import Path
from urllib.parse import urlparse

import yaml

from .models import Credential, RunConfig, Server


class ConfigError(ValueError):
    """A non-interactive configuration error that is safe to show to operators."""


def _required(mapping: dict, key: str, location: str) -> object:
    value = mapping.get(key)
    if value is None or value == "":
        raise ConfigError(f"Missing required field: {location}.{key}")
    return value


def load_run_config(path: Path, servers_path: Path, *, workspace: Path, model: str | None = None,
                    run_id: str | None = None) -> RunConfig:
    """Build a run config from YAML without reading or prompting for secret text."""
    if not path.exists():
        raise ConfigError(f"Configuration file not found: {path}")
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    except yaml.YAMLError as exc:
        raise ConfigError(f"Invalid YAML in {path}: {exc}") from exc
    if not isinstance(data, dict):
        raise ConfigError("Configuration root must be a mapping")
    ticket = _required(data, "ticket", "config")
    if not isinstance(ticket, dict):
        raise ConfigError("ticket must be a mapping")
    ticket_type = str(_required(ticket, "type", "ticket")).lower()
    if ticket_type not in {"bug", "feature"}:
        raise ConfigError("ticket.type must be bug or feature")
    ticket_ref = str(_required(ticket, "ref", "ticket"))
    has_text, has_file = bool(ticket.get("text")), bool(ticket.get("text_file"))
    if has_text == has_file:
        raise ConfigError("ticket requires exactly one of text or text_file")
    if has_file:
        text_path = Path(str(ticket["text_file"]))
        if not text_path.is_absolute():
            text_path = path.parent / text_path
        if not text_path.exists():
            raise ConfigError(f"ticket.text_file not found: {text_path}")
        ticket_text = text_path.read_text(encoding="utf-8")
    else:
        ticket_text = str(ticket["text"])
    raw_users = _required(data, "users", "config")
    if not isinstance(raw_users, list) or not raw_users:
        raise ConfigError("users must be a non-empty list")
    users: list[Credential] = []
    import os
    for index, raw_user in enumerate(raw_users, 1):
        if not isinstance(raw_user, dict):
            raise ConfigError(f"users[{index}] must be a mapping")
        label = str(_required(raw_user, "label", f"users[{index}]"))
        username_env = str(_required(raw_user, "username_env", f"users[{index}]"))
        password_env = str(_required(raw_user, "password_env", f"users[{index}]"))
        username, password = os.getenv(username_env), os.getenv(password_env)
        if not username:
            raise ConfigError(f"Missing environment variable: {username_env}")
        if not password:
            raise ConfigError(f"Missing environment variable: {password_env}")
        users.append(Credential(label, username, password, str(raw_user.get("role", ""))))
    servers = {server.name: server for server in load_servers(servers_path)}
    raw_servers = _required(data, "servers", "config")
    if not isinstance(raw_servers, dict):
        raise ConfigError("servers must be a mapping")
    verify_name = str(_required(raw_servers, "verify", "servers"))
    if verify_name not in servers:
        raise ConfigError(f"Unknown verify server: {verify_name} (add it to {servers_path})")
    repro_name = raw_servers.get("repro")
    if ticket_type == "bug" and not repro_name:
        raise ConfigError("Missing required field: servers.repro for a bug ticket")
    if repro_name and str(repro_name) not in servers:
        raise ConfigError(f"Unknown reproduce server: {repro_name} (add it to {servers_path})")
    max_agents = data.get("max_agents", 3)
    if not isinstance(max_agents, int) or max_agents < 1:
        raise ConfigError("max_agents must be an integer of at least 1")
    return RunConfig(ticket_type, ticket_ref, ticket_text, users, servers[verify_name],
                     servers.get(str(repro_name)) if repro_name else None,
                     bool(data.get("allow_live_writes", False)), bool(data.get("headed", False)),
                     max_agents, workspace.resolve(), model, True, run_id or "")


def _ask(prompt: str, default: str = "") -> str:
    suffix = f" [{default}]" if default else ""
    return input(f"{prompt}{suffix}: ").strip() or default


def _yes_no(prompt: str, default: bool = False) -> bool:
    answer = _ask(prompt, "y" if default else "n").lower()
    return answer in {"y", "yes"}


def load_servers(path: Path) -> list[Server]:
    if not path.exists():
        return []
    raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    items = raw.get("servers", raw if isinstance(raw, list) else [])
    servers = []
    for item in items:
        if not {"name", "url", "kind"} <= set(item):
            raise ValueError(f"Invalid server registry entry in {path}")
        servers.append(Server(name=item["name"], url=item["url"].rstrip("/"), kind=item["kind"]))
    return servers


def choose_server(label: str, servers: list[Server], required: bool) -> Server | None:
    if not required and not _yes_no(f"Choose a {label} server?", False):
        return None
    print(f"\nAvailable {label} servers:")
    for index, server in enumerate(servers, 1):
        print(f"  {index}. {server.name} ({server.kind}) — {server.url}")
    raw = _ask("Select number, or type a new URL")
    if raw.isdigit() and 1 <= int(raw) <= len(servers):
        return servers[int(raw) - 1]
    parsed = urlparse(raw)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        raise ValueError("Server URL must be an http(s) URL")
    kind = _ask("Server kind: staging | live", "staging").lower()
    if kind not in {"staging", "live"}:
        raise ValueError("Server kind must be staging or live")
    return Server(name=parsed.netloc, url=raw.rstrip("/"), kind=kind)


def _multiline_ticket() -> str:
    print("Paste ticket description; enter END on a line by itself to finish (blank is allowed).")
    lines: list[str] = []
    while True:
        line = input()
        if line == "END":
            return "\n".join(lines).strip()
        lines.append(line)


def collect_run_config(*, workspace: Path, servers_path: Path, headed: bool, max_agents: int,
                       model: str | None, assume_yes: bool) -> RunConfig:
    ticket_type = _ask("Ticket type: bug | feature | unknown", "unknown").lower()
    if ticket_type not in {"bug", "feature", "unknown"}:
        raise ValueError("Ticket type must be bug, feature, or unknown")
    ticket_ref = _ask("Ticket ID or URL", "QA")
    ticket_text = _multiline_ticket()
    count = int(_ask("How many users/credentials", "1"))
    if count < 1:
        raise ValueError("At least one credential is required")
    users = []
    for number in range(1, count + 1):
        label = _ask(f"User {number} label", f"user{number}")
        username = _ask(f"User {number} username")
        password = getpass.getpass(f"User {number} password: ")
        if not username or not password:
            raise ValueError("Username and password are required")
        users.append(Credential(label, username, password, _ask(f"User {number} role")))
    servers = load_servers(servers_path)
    repro = choose_server("reproduce", servers, ticket_type == "bug")
    verify = choose_server("verify", servers, True)
    allow_live_writes = False
    if any(s and s.kind == "live" for s in (repro, verify)):
        allow_live_writes = _yes_no("Allow create/edit/delete on live (test records only)?", False)
    effective_headed = headed or _yes_no("Use visible browser?", False)
    effective_agents = int(_ask("Maximum parallel workers", str(max_agents)))
    config = RunConfig(ticket_type, ticket_ref, ticket_text, users, verify, repro, allow_live_writes,
                       effective_headed, effective_agents, workspace.resolve(), model, assume_yes)
    print("\nRun summary (passwords are never displayed):")
    print(f"  Ticket: {config.ticket_ref} ({config.ticket_type})")
    print(f"  Users: {', '.join(u.label for u in config.users)}")
    print(f"  Reproduce: {config.repro_server.url if config.repro_server else 'not selected'}")
    print(f"  Verify: {config.verify_server.url}; browser: {'headed' if config.headed else 'headless'}")
    if not assume_yes and not _yes_no("Continue?", True):
        raise SystemExit("Cancelled by operator")
    return config
