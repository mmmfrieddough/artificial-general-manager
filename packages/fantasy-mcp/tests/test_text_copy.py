"""A text copy left beside a structured result reaches the model as a second
copy of it, and nothing reports it."""

from dataclasses import dataclass

import anyio
from fantasy_mcp import Server
from mcp.types import CallToolResult


@dataclass(frozen=True)
class Player:
    name: str
    scored: float


def test_a_structured_result_is_sent_without_its_text_copy() -> None:
    """A tuple output is the case the SDK copies one block per item."""
    server = Server(name="test")

    @server.tool()
    async def one() -> Player:
        return Player(name="Herbert", scored=0.0)

    @server.tool()
    async def many() -> tuple[Player, ...]:
        return (Player(name="Herbert", scored=0.0), Player(name="Young", scored=3.0))

    for tool in ("one", "many"):
        result = anyio.run(server.call_tool, tool, {})
        assert isinstance(result, CallToolResult)
        assert result.structured_content is not None, tool
        assert result.content == [], tool
