"""Agent-facing stdio MCP adapter for ESPN Fantasy."""

import os
from dataclasses import dataclass
from importlib.metadata import version
from pathlib import Path
from typing import Literal

from fantasy_telemetry import configure, log_file
from mcp.server.mcpserver import MCPServer

SERVICE = "espn-fantasy-mcp"
PROFILE_PATH_VARIABLE = "AGM_ESPN_PROFILE"


@dataclass(frozen=True)
class ConnectionStatus:
    status: Literal["not_configured", "unknown"]


def profile_path() -> Path:
    configured = os.environ.get(PROFILE_PATH_VARIABLE)
    if configured:
        return Path(configured)
    # An MCP child's environment is nearly bare: `HOME` arrives, `XDG_STATE_HOME`
    # does not, so the conventional state lookup would resolve somewhere else.
    return Path.home() / ".local" / "state" / "agm" / "espn-profile.json"


def build_server() -> MCPServer:
    server = MCPServer(name="espn-fantasy", version=version("espn-fantasy-mcp"))

    @server.tool()
    def espn_get_auth_status() -> ConnectionStatus:
        """Report whether this installation has its ESPN league and credentials.

        `not_configured`: not supplied yet, so every other ESPN operation is
        unavailable until the owner supplies them.
        `unknown`: supplied, and never checked against ESPN since.
        """
        if profile_path().exists():
            return ConnectionStatus(status="unknown")
        return ConnectionStatus(status="not_configured")

    return server


def main() -> None:
    configure(service=SERVICE, destination=log_file(SERVICE))
    build_server().run()
