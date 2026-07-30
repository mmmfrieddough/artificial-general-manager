# MCP Authoring and Transport Research

**Research date:** July 28, 2026
**Scope:** Current MCP transport and tool-authoring guidance, OpenClaw's MCP lifecycle, and proven server design patterns relevant to this project.

## Conclusions for this project

- Use three distinct local MCP domains over `stdio`, launched and supervised
  by OpenClaw as their capabilities are released: ESPN Fantasy, non-ESPN
  Fantasy Data, and pure Fantasy Tools. This conclusion was expanded by ADR
  0024 after the external-data consumer inventory.
- Treat standard output as a protocol-only channel. Diagnostics go to standard error through structured, secret-safe logging.
- Keep each server's visible tool set small and purpose-oriented. Do not expose ESPN's upstream endpoint structure directly.
- Keep MCP agent-facing. Events and current-reference preparation reuse shared
  application libraries and canonical state rather than calling MCP.
- Use explicit JSON Schemas, structured results, stable error codes, and actionable recovery text.
- Bind the ESPN MCP server to one installation profile and one league. Ordinary tools should not accept a league identifier.
- Keep mutable installation state and ESPN credentials outside the repository. The MCP process may read that state, but it should not own an independent in-memory source of truth.
- Do not add HTTP, OAuth, discovery, or multi-tenant authorization machinery unless a future deployment actually requires remote MCP access.

## Transport findings

The MCP transport specification defines `stdio` as a client-launched subprocess whose standard input and output carry JSON-RPC messages. It explicitly permits standard error for logging and requires that standard output contain no non-protocol output. This is a natural fit for an MCP server used only by a colocated OpenClaw instance.

Streamable HTTP is useful when clients must connect over a network or when the server has an independent lifecycle. It also introduces HTTP-specific concerns including origin validation, authentication, session handling, and network exposure. None of those capabilities solve a current project requirement.

OpenClaw's current MCP documentation describes registration and lifecycle
management for local `stdio` servers, including command/argument/working
directory configuration, tool filters, runtime reload, idle retirement, and
subprocess-tree cleanup. The implementation should verify the exact behavior
against the pinned OpenClaw release rather than treating documentation from
the moving `main` branch as the deployed contract.

## Tool and interface findings

The MCP tools specification supports declared input schemas and structured output. Tools should:

- represent user-level operations rather than transport mechanics;
- have narrow, unambiguous names and descriptions;
- return concise structured data plus enough human-readable context for an agent;
- distinguish invalid input, authorization/configuration failure, upstream failure, and a valid empty result;
- avoid returning secrets, raw cookies, or unnecessarily large upstream payloads; and
- expose only the tools needed for the installation's use cases.

GitHub's MCP server demonstrates limiting the active surface through toolsets and individual tool allowlists. Sentry's MCP security design illustrates the broader principle that resource constraints and upstream credentials belong in the server-side trust boundary rather than in ordinary model-selected arguments. Although those projects support substantially broader deployments, these interface lessons apply here.

The official MCP reference-server repository describes its servers as educational examples rather than production-ready templates. They are useful for protocol conventions, but their operational choices should not be copied without evaluating this project's narrower deployment.

## Recommended API layering

The shared `espn-fantasy` library should expose semantic application operations and domain types. It should neither mirror ESPN's endpoints nor mirror MCP tools one-for-one.

```text
ESPN endpoints and payloads
          ↓
transport/parsing adapters
          ↓
shared fantasy domain operations
          ↓
MCP-specific tool translation
```

This boundary allows other project components to reuse the same league, roster, matchup, transaction, and validation behavior without inheriting MCP schemas. It also contains upstream ESPN changes below the shared semantic interface and lets MCP responses remain optimized for agent use.

Some MCP tools may map closely to one library operation, but that should be a consequence of matching semantics rather than a required architectural rule. Setup and credential replacement are orchestration operations spanning storage, validation, authorization, and notification; they should not be forced into the ESPN client abstraction.

## Revalidation triggers

Revisit these findings before implementation if:

- OpenClaw changes its local MCP registration or subprocess lifecycle;
- the pinned MCP SDK changes its stable transport or structured-output APIs;
- the server must support a remote client;
- one installation must serve multiple owners or leagues; or
- credentials must be submitted without entering the model-visible Telegram conversation.

## Authoritative and proven sources

- [MCP transport specification](https://modelcontextprotocol.io/specification/2025-11-25/basic/transports)
- [MCP server authoring guide](https://modelcontextprotocol.io/docs/develop/build-server)
- [MCP tools specification](https://modelcontextprotocol.io/specification/2025-06-18/server/tools)
- [Official MCP Python SDK](https://github.com/modelcontextprotocol/python-sdk)
- [Official MCP reference servers](https://github.com/modelcontextprotocol/servers)
- [OpenClaw MCP documentation](https://github.com/openclaw/openclaw/blob/main/docs/cli/mcp.md)
- [GitHub MCP Server](https://github.com/github/github-mcp-server)
- [Sentry MCP security design](https://github.com/getsentry/sentry-mcp/blob/main/docs/security.md)
