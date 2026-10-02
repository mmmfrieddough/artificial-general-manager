"""The MCP server every agent-facing adapter is built on."""

import json
import math
import re
from decimal import Decimal
from typing import Any

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.context import Context
from mcp.types import CallToolResult, InputRequiredResult, TextContent

# The keys a JavaScript object enumerates first, in numeric order.
_ARRAY_INDEX = re.compile(r"0|[1-9][0-9]*")
_MAX_ARRAY_INDEX = 2**32 - 2


class Server(MCPServer[Any]):
    """An `MCPServer` whose text mirror of a structured result reads exactly as
    OpenClaw renders that result.

    OpenClaw shows the model its own rendering of `structuredContent` and drops
    a text block only when it is byte-identical to
    `JSON.stringify(structuredContent, null, 2)`. The SDK writes the mirror
    with Python's number formatting, so `0.0` against JavaScript's `0` would
    send every result twice.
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
            mirror = TextContent(type="text", text=js_json(result.structured_content))
            return result.model_copy(update={"content": [mirror]})
        return result


def _mirrors(content: list[Any], structured: dict[str, Any]) -> bool:
    """Whether `content` is only the SDK's text copy of `structured`. A tuple
    output is structured as `{"result": [...]}` but mirrored one block per item."""
    if not content or not all(isinstance(block, TextContent) for block in content):
        return False
    try:
        parsed = [json.loads(block.text) for block in content]
    except ValueError:
        return False
    return parsed == [structured] or (
        list(structured) == ["result"] and parsed == structured["result"]
    )


def js_json(value: Any, indent: str = "") -> str:
    """`JSON.stringify(value, null, 2)` for a value parsed from JSON."""
    inner = indent + "  "
    match value:
        case None:
            return "null"
        case bool():
            return "true" if value else "false"
        case int():
            return str(value)
        case float():
            return _js_number(value)
        case str():
            return json.dumps(value, ensure_ascii=False)
        case list():
            if not value:
                return "[]"
            items = ",\n".join(inner + js_json(item, inner) for item in value)
            return f"[\n{items}\n{indent}]"
        case dict():
            if not value:
                return "{}"
            index = sorted((key for key in value if _is_array_index(key)), key=int)
            keys = index + [key for key in value if not _is_array_index(key)]
            items = ",\n".join(
                f"{inner}{json.dumps(key, ensure_ascii=False)}: {js_json(value[key], inner)}"
                for key in keys
            )
            return f"{{\n{items}\n{indent}}}"
    raise TypeError(f"not a JSON value: {type(value).__name__}")


def _is_array_index(key: str) -> bool:
    return bool(_ARRAY_INDEX.fullmatch(key)) and int(key) <= _MAX_ARRAY_INDEX


def _js_number(number: float) -> str:
    """ECMAScript's Number::toString, from the shortest digits that round-trip."""
    if not math.isfinite(number):
        return "null"
    if number == 0:
        return "0"
    sign = "-" if number < 0 else ""
    _, digit_tuple, exponent = Decimal(repr(abs(number))).normalize().as_tuple()
    digits = "".join(map(str, digit_tuple))
    k = len(digits)
    n = k + int(exponent)
    if k <= n <= 21:
        return sign + digits + "0" * (n - k)
    if 0 < n <= 21:
        return f"{sign}{digits[:n]}.{digits[n:]}"
    if -6 < n <= 0:
        return f"{sign}0.{'0' * -n}{digits}"
    e = n - 1
    mantissa = digits if k == 1 else f"{digits[0]}.{digits[1:]}"
    return f"{sign}{mantissa}e{'+' if e > 0 else '-'}{abs(e)}"
