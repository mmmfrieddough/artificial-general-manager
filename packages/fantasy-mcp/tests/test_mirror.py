"""A mirror that differs from OpenClaw's rendering by a byte is sent to the
model as a second copy of the result, and nothing reports it."""

import json
import subprocess
from dataclasses import dataclass

import anyio
from fantasy_mcp import Server
from mcp.types import CallToolResult, TextContent

# What OpenClaw compares the mirror against, over a result parsed from the wire.
RENDER = (
    "process.stdout.write(JSON.stringify("
    "JSON.parse(require('fs').readFileSync(0, 'utf8')), null, 2))"
)
AWKWARD_NUMBERS = [0.0, -2.0, 12.0, 12.61531449, 1e-7, 0.00001, 1.5e-05, 1e21, 1.5e22]


@dataclass(frozen=True)
class Awkward:
    numbers: list[float]
    by_key: dict[str, float]
    names: list[str]
    nothing: list[int]
    flags: dict[str, bool | None]


def test_the_mirror_is_what_javascript_renders_from_the_structured_result() -> None:
    server = Server(name="test")

    @server.tool()
    async def awkward() -> Awkward:
        return Awkward(
            numbers=AWKWARD_NUMBERS,
            by_key={"10": 1.0, "a": 2.5, "2": 3.0, "01": 4.0},
            names=["Tre’ Harris", "line\nbreak\ttab"],
            nothing=[],
            flags={"on": True, "unknown": None},
        )

    result = anyio.run(server.call_tool, "awkward", {})
    assert isinstance(result, CallToolResult)
    [mirror] = result.content
    assert isinstance(mirror, TextContent)
    rendered = subprocess.run(
        ["node", "-e", RENDER],
        input=json.dumps(result.structured_content),
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    assert mirror.text == rendered
