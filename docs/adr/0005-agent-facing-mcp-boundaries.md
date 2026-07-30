# ADR 0005: Keep MCP agent-facing and run two separate MCP services

**Status:** Superseded by [ADR 0021](0021-single-league-stdio-mcp.md)
**Date:** July 22, 2026

## Context

The agent needs both ESPN actions and generic deterministic fantasy calculations. These domains have different responsibilities and potential reuse. MCP is useful as a typed agent tool protocol, but using it for internal calls would add indirection where ordinary library imports suffice.

## Decision

Run two independent loopback Streamable HTTP MCP processes from the start:

- ESPN Fantasy MCP exposes `espn_*` tools and imports `espn-fantasy`.
- Fantasy Tools MCP exposes `fantasy_*` tools and imports `fantasy-engine`.

Fantasy Events imports `espn-fantasy` directly and does not call the ESPN MCP. MCP is the OpenClaw agent-facing boundary, not the default internal service-to-service protocol.

The processes may share reusable MCP/server scaffolding without merging tool namespaces or domain ownership. Separate Unix users are not required by this decision and depend on actual privilege needs.

## Consequences

- ESPN tools remain plausibly publishable without owner-specific strategy or event behavior.
- Deterministic calculations remain generic and independently testable.
- A second port, process, systemd unit, health check, and MCP registration are accepted overhead.
- Both ESPN MCP and Fantasy Events need protected ESPN credentials in their separate processes.
- Combining the servers is reconsidered only if measured overhead materially blocks a functional vertical slice.

## Alternatives rejected

- One undifferentiated MCP server by default.
- MCP calls from Fantasy Events to ESPN MCP.
- MCP resources/subscriptions as the league-event path.
