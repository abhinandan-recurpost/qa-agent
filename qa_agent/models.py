from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime
from pathlib import Path
import re


@dataclass(frozen=True)
class Credential:
    label: str
    username: str
    password: str
    role: str = ""

    def public_dict(self) -> dict[str, str]:
        return {"label": self.label, "username": self.username, "role": self.role}


@dataclass(frozen=True)
class Server:
    name: str
    url: str
    kind: str  # staging | live


@dataclass
class RunConfig:
    ticket_type: str
    ticket_ref: str
    ticket_text: str
    users: list[Credential]
    verify_server: Server
    repro_server: Server | None
    allow_live_writes: bool
    headed: bool
    max_agents: int
    workspace: Path
    model: str | None = None
    assume_yes: bool = False
    run_id: str = field(default="")

    def __post_init__(self) -> None:
        if not self.run_id:
            slug = re.sub(r"[^a-z0-9]+", "-", self.ticket_ref.lower()).strip("-") or "qa"
            self.run_id = f"{slug}_{datetime.now():%Y%m%d-%H%M}"

    @property
    def case_prefix(self) -> str:
        return re.sub(r"[^A-Za-z0-9]+", "-", self.ticket_ref.upper()).strip("-") or "QA"

    @property
    def run_dir(self) -> Path:
        return self.workspace / "qa_runs" / self.run_id

    def public_dict(self) -> dict:
        value = asdict(self)
        value["workspace"] = str(self.workspace)
        value["verify_server"] = asdict(self.verify_server)
        value["repro_server"] = asdict(self.repro_server) if self.repro_server else None
        value["users"] = [user.public_dict() for user in self.users]
        return value
