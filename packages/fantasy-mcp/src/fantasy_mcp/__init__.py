"""The MCP server every agent-facing adapter is built on, and the way each one
names a player."""

from dataclasses import dataclass
from typing import Any

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.context import Context
from mcp.server.mcpserver.exceptions import ToolError, UnexpectedToolError
from mcp.types import CallToolResult, InputRequiredResult


@dataclass(frozen=True)
class NamedPlayer:
    """A player as a result lists him: the id every tool takes, beside the name
    the owner knows him by."""

    player_id: int
    name: str | None
    """None, with `position` and `pro_team`, for a player ESPN returned nothing for."""

    position: str | None
    pro_team: str | None


class Server(MCPServer[Any]):
    """An `MCPServer` that sends a structured result without the SDK's text copy,
    and the message of every failure its tools anticipate.

    OpenClaw shows the model its own rendering of `structuredContent` and keeps
    any text block that is not character-for-character that rendering, which the
    SDK's copy never is, so the model would read every result twice. A tool
    that returns its own `CallToolResult` loses any text beside a structured
    result too.

    The SDK shows the model a failure's message only when it is a `ToolError`,
    and the libraries beneath the tools refuse with their own exceptions, so
    each one raised as an `anticipated` type reaches the model as a `ToolError`.
    """

    def __init__(
        self,
        *args: Any,
        anticipated: tuple[type[Exception], ...] = (),
        **kwargs: Any,
    ) -> None:
        super().__init__(*args, **kwargs)
        self._anticipated = anticipated

    async def call_tool(
        self,
        name: str,
        arguments: dict[str, Any],
        context: Context[Any, Any] | None = None,
    ) -> CallToolResult | InputRequiredResult:
        try:
            result = await super().call_tool(name, arguments, context)
        except UnexpectedToolError as crash:
            cause = crash.__cause__
            if isinstance(cause, self._anticipated):
                raise ToolError(f"Error executing tool {name}: {cause}") from cause
            raise
        if isinstance(result, CallToolResult) and result.structured_content is not None:
            return result.model_copy(update={"content": []})
        return result
