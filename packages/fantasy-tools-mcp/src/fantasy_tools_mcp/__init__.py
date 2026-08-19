"""Agent-facing stdio MCP adapter for deterministic fantasy calculations."""

from importlib.metadata import version

from mcp.server.mcpserver import MCPServer


def main() -> None:
    # No tools yet: `fantasy-engine` holds no calculation to expose.
    MCPServer(name="fantasy-tools", version=version("fantasy-tools-mcp")).run()
