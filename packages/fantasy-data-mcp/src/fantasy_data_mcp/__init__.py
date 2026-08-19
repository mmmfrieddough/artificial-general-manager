"""Agent-facing stdio MCP adapter for current football data."""

from importlib.metadata import version

from mcp.server.mcpserver import MCPServer


def main() -> None:
    # No tools yet: `fantasy-data` reads no source.
    MCPServer(name="fantasy-data", version=version("fantasy-data-mcp")).run()
