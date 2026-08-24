"""Tools registered but never named, which the model is not offered at all."""

import json
from collections.abc import Callable
from pathlib import Path

import anyio
import espn_fantasy_mcp
import fantasy_tools_mcp
from mcp.server.mcpserver import MCPServer
from mcp.types import Tool

CONFIG = Path(__file__).resolve().parent.parent / "openclaw/config/openclaw.json"

SERVERS: dict[str, Callable[[], MCPServer]] = {
    "espn-fantasy": espn_fantasy_mcp.build_server,
    "fantasy-tools": fantasy_tools_mcp.build_server,
}


def tools(build: Callable[[], MCPServer]) -> list[Tool]:
    return anyio.run(build().list_tools)


def included(name: str) -> set[str]:
    config = json.loads(CONFIG.read_text(encoding="utf-8"))
    return set(config["mcp"]["servers"][name]["toolFilter"]["include"])


def test_every_registered_tool_is_one_the_agent_can_see() -> None:
    """Equality rather than inclusion, because every tool a server registers is
    one this installation releases. Holding a registered tool back from the
    model is a decision, and changing this assertion is where it is made."""
    for name, build in SERVERS.items():
        assert {tool.name for tool in tools(build)} == included(name), name


def test_every_tool_answers_in_a_shape_rather_than_in_prose() -> None:
    """A return type the schema generator cannot model is not an error: the
    tool keeps working and hands the model a Python repr to read instead.
    `slots=True` on the returned dataclass is what does it, and only on the
    outermost one."""
    for name, build in SERVERS.items():
        for tool in tools(build):
            assert tool.output_schema is not None, f"{name}: {tool.name}"
