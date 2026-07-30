# ADR 0021: Use single-league stdio MCP adapters over shared semantic libraries

**Status:** Superseded by [ADR 0024](0024-three-mcp-shared-source-state.md)
**Date:** July 28, 2026
**Supersedes:** [ADR 0005](0005-agent-facing-mcp-boundaries.md)

## Context

The agent needs separate ESPN and generic deterministic fantasy tool
namespaces, while Fantasy Events needs the ESPN integration without an agent
protocol hop. The original design selected two independently supervised
loopback Streamable HTTP services.

The deployed system is instead one personal OpenClaw installation managing one
ESPN fantasy-football league on the same host. It has no remote MCP consumer,
does not need server-initiated MCP notifications, and should not pay for ports,
HTTP origin/authentication policy, separate MCP systemd units, or repeated
league identifiers in every tool call.

The shared ESPN package must serve the MCP adapter and Fantasy Events without
becoming either a raw ESPN endpoint mirror or a copy of model-facing schemas.

## Decision

Run two separate local MCP adapters using stdio:

- ESPN Fantasy MCP exposes `espn_*` tools and imports `espn-fantasy`.
- Fantasy Tools MCP exposes `fantasy_*` tools and imports `fantasy-engine`.

OpenClaw owns their saved definitions and child-process lifecycle. The
adapters expose no listening sockets and require no local MCP OAuth. Stdout is
reserved for protocol traffic and diagnostics use redacted stderr/structured
logging.

Fantasy Events imports `espn-fantasy` directly and never calls the ESPN MCP.
MCP remains the agent-facing boundary, not the internal service-to-service
protocol.

One installation is durably bound to one owner-confirmed ESPN league. The
mutable installation profile supplies league, season, and expected team/owner
identity. Ordinary tool schemas omit league ID. Initial connection may accept
an owner-supplied league ID, and later league change requires explicit
owner-confirmed reconfiguration rather than an ordinary tool parameter.

`espn-fantasy` exposes normalized, application-oriented semantic operations.
It owns authentication, ESPN HTTP behavior and wire details, parsing,
classification, verification, and redaction. MCP adapters translate between
concise model-facing requests/results and this shared API; the mapping need not
be one-to-one.

## Consequences

- The two semantic namespaces and package boundaries remain independently
  testable and plausibly publishable.
- Two network ports, MCP HTTP authentication/origin handling, health
  endpoints, and MCP systemd units disappear.
- OpenClaw may cache or reap stdio children; pinned lifecycle, cleanup, and
  failure behavior require contract tests.
- The ESPN child inherits the OpenClaw execution identity. Host permissions
  must allow its narrow credential access while Fantasy Tools and generic
  model-facing filesystem capabilities remain excluded.
- Callers cannot use an ordinary tool request to inspect or act on another
  league.
- A future remote or multi-tenant consumer would require a new transport,
  authentication, scoping, and threat-model decision.

## Alternatives rejected

- Keep Streamable HTTP merely because it is an official transport.
- Merge ESPN and deterministic fantasy tools into one undifferentiated server.
- Pass league ID on every ordinary tool call.
- Store league binding only in child-process memory or mutate it through a
  general setup API.
- Make MCP the Fantasy Events-to-ESPN internal boundary.
- Mirror raw ESPN endpoints or duplicate every MCP schema inside the shared
  library.
