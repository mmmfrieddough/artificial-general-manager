"""Agent-facing stdio MCP adapter for deterministic fantasy calculations."""

from importlib.metadata import version

from fantasy_telemetry import configure, log_file
from mcp.server.mcpserver import MCPServer

SERVICE = "fantasy-tools-mcp"


def main() -> None:
    configure(service=SERVICE, destination=log_file(SERVICE))
    # No tools yet: `fantasy-engine` holds no calculation to expose.
    MCPServer(name="fantasy-tools", version=version("fantasy-tools-mcp")).run()
