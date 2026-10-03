"""The MCP server every agent-facing adapter is built on."""

import json
from typing import Any

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.context import Context
from mcp.types import CallToolResult, InputRequiredResult, TextContent


class Server(MCPServer[Any]):
    """An `MCPServer` that sends a structured result without the SDK's text copy.

    OpenClaw shows the model its own rendering of `structuredContent` and keeps
    any text block that is not character-for-character that rendering, which the
    SDK's copy never is, so the model would read every result twice.
    """

    async def call_tool(
        self,
        name: str,
        arguments: dict[str, Any],
        context: Context[Any, Any] | None = None,
    ) -> CallToolResult | InputRequiredResult:
        result = await super().call_tool(name, arguments, context)
        if (
            isinstance(result, CallToolResult)
            and result.structured_content is not None
            and _mirrors(result.content, result.structured_content)
        ):
            return result.model_copy(update={"content": []})
        return result


def _mirrors(content: list[Any], structured: dict[str, Any]) -> bool:
    """Whether `content` is only the SDK's text copy of `structured`. A tuple
    output is structured as `{"result": [...]}` but copied one block per item."""
    if not content or not all(isinstance(block, TextContent) for block in content):
        return False
    try:
        parsed = [json.loads(block.text) for block in content]
    except ValueError:
        return False
    return parsed == [structured] or (
        list(structured) == ["result"] and parsed == structured["result"]
    )
