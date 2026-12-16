"""A refusal reaches the model in its own words, and a crash does not."""

import anyio
import pytest
from fantasy_mcp import Server
from mcp.server.mcpserver.exceptions import ToolError, UnexpectedToolError


class Refused(Exception):
    pass


def server() -> Server:
    server = Server(name="test", anticipated=(Refused,))

    @server.tool()
    async def refuses() -> str:
        raise Refused("this league has no week 19")

    @server.tool()
    async def crashes() -> str:
        raise KeyError("internal detail")

    return server


def test_an_anticipated_failure_reaches_the_model_with_its_message() -> None:
    with pytest.raises(ToolError) as refused:
        anyio.run(server().call_tool, "refuses", {})

    assert not isinstance(refused.value, UnexpectedToolError)
    assert (
        str(refused.value) == "Error executing tool refuses: this league has no week 19"
    )


def test_any_other_failure_stays_a_crash_whose_message_is_withheld() -> None:
    with pytest.raises(UnexpectedToolError) as crashed:
        anyio.run(server().call_tool, "crashes", {})

    assert "internal detail" not in str(crashed.value)
