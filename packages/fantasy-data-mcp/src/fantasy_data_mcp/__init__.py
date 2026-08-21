"""Agent-facing stdio MCP adapter for current football data."""

from importlib.metadata import version

from fantasy_telemetry import configure, log_file
from mcp.server.mcpserver import MCPServer

SERVICE = "fantasy-data-mcp"


def main() -> None:
    configure(service=SERVICE, destination=log_file(SERVICE))
    # No tools yet: `fantasy-data` reads no source.
    MCPServer(name="fantasy-data", version=version("fantasy-data-mcp")).run()
