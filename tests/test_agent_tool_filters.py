"""Tools registered but never named, which the model is not offered at all."""

import json
from collections.abc import Callable
from pathlib import Path

import anyio
import espn_fantasy_mcp
import fantasy_data_mcp
import fantasy_tools_mcp
import pytest
from mcp.server.mcpserver import MCPServer
from mcp.types import Tool

CONFIG = Path(__file__).resolve().parent.parent / "openclaw/config/openclaw.json"

SERVERS: dict[str, Callable[[], MCPServer]] = {
    "espn-fantasy": espn_fantasy_mcp.build_server,
    "fantasy-data": fantasy_data_mcp.build_server,
    "fantasy-tools": fantasy_tools_mcp.build_server,
}


@pytest.fixture(autouse=True)
def home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Building a server opens the state files, and unqualified they are the
    ones this machine's own runs have written. A checkout behind whatever last
    migrated them then fails here for a reason that has nothing to do with the
    tools it registers."""
    monkeypatch.setenv("HOME", str(tmp_path))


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


DESCRIPTION_LIMIT = 1200
"""Characters of a tool's description the pinned OpenClaw release passes to the
model. It cuts the rest and appends "...", and nothing reports the cut."""


def test_every_tool_description_reaches_the_model_whole() -> None:
    """A parameter's own description travels whole in the input schema, so
    guidance about one argument belongs there rather than here."""
    for name, build in SERVERS.items():
        for tool in tools(build):
            length = len(tool.description or "")
            assert length <= DESCRIPTION_LIMIT, f"{name}: {tool.name} is {length}"
