"""Optional Claude Agent SDK bridge.

The core pipeline deliberately remains inspectable without an API key. Install the
requirements and set ANTHROPIC_API_KEY before enabling agent-driven phases.
"""
from __future__ import annotations

import importlib.util
import os

from .models import RunConfig
from .prompts import SYSTEM_PROMPTS


def sdk_available() -> bool:
    return bool(os.getenv("ANTHROPIC_API_KEY")) and importlib.util.find_spec("claude_agent_sdk") is not None


def playwright_mcp(headed: bool) -> dict:
    # Pin this version in production after validating it in your environment.
    args = ["@playwright/mcp@latest"] + (["--headed"] if headed else [])
    return {"command": "npx", "args": args}


def make_options(role: str, config: RunConfig, allowed_tools: list[str]):
    """Build SDK options lazily, so the package remains usable for local planning.

    Custom `human`, `results`, and `runner` MCP servers are intentionally supplied
    by the host integration; their tool names stay in each role's allow-list.
    """
    from claude_agent_sdk import ClaudeAgentOptions  # type: ignore
    return ClaudeAgentOptions(
        allowed_tools=allowed_tools,
        model=config.model,
        system_prompt=SYSTEM_PROMPTS[role],
    )


async def run_agent(role: str, config: RunConfig, prompt: str, allowed_tools: list[str]) -> str:
    if not sdk_available():
        raise RuntimeError("Claude Agent SDK or ANTHROPIC_API_KEY is unavailable; create/edit plan artifacts and rerun after setup.")
    # Imports are intentionally lazy so intake/scaffolding works without optional dependencies.
    from claude_agent_sdk import ClaudeSDKClient  # type: ignore
    options = make_options(role, config, allowed_tools)
    async with ClaudeSDKClient(options=options) as client:
        await client.query(prompt)
        messages = []
        async for message in client.receive_response():
            messages.append(str(message))
    return "\n".join(messages)
