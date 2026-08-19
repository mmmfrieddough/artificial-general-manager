# The project's own stdio MCP adapters under the pinned release

**Status:** Observation against the pinned release
**Checked:** August 19, 2026
**Related:** `NFR-SEC-001`, `NFR-SEC-013`, `NFR-MNT-012`, `NFR-MNT-014`,
`NFR-OPS-008`, `NFR-OPS-009`, `NFR-OPS-011`, ADR 0020, ADR 0024, ADR 0042,
`AS-OPENCLAW-02`, `docs/research/mcp-authoring-and-transport.md`

`docs/research/openclaw-capability-catalog-and-mcp.md` established how OpenClaw
2026.7.1 runs local stdio MCP servers, using three standard-library stub
scripts. This record replaces those stubs with the project's own adapters,
built on the official MCP Python SDK, and reruns the parts of that exercise
that depend on what the server actually is.

Everything here was observed on the date above against OpenClaw 2026.7.1
(`2d2ddc4`) from the `nix develop .#openclaw` shell, `mcp` 2.0.0 on Python
3.14.6, and the repository's own `openclaw/config/openclaw.json`.

Every claim is **Observed** unless it carries a different state, in the
vocabulary `docs/research/README.md` sets out.

## 1. What the three adapters are

Three console-script entry points, one per package, each resolved through
`PATH` rather than an absolute store path:

| Entry point | Server name | Declares |
| --- | --- | --- |
| `espn-fantasy-mcp` | `espn-fantasy` | `espn_get_auth_status` |
| `fantasy-tools-mcp` | `fantasy-tools` | nothing yet |
| `fantasy-data-mcp` | `fantasy-data` | nothing yet |

The two empty ones are packaged rather than populated: their libraries hold no
released capability, and `fantasy-data` is additionally disabled in the
configuration.

## 2. The stdio contract, measured without OpenClaw

Each entry point was driven directly: `initialize`, `notifications/initialized`,
`tools/list`, and for the ESPN adapter a `tools/call`, written to its standard
input with its two output streams captured separately.

| Entry point | Served in | Exited | stdout | stderr |
| --- | ---: | ---: | --- | --- |
| `espn-fantasy-mcp` | 0.38s | 0.06s after stdin close | 3 JSON-RPC messages, 0 other lines | silent |
| `fantasy-tools-mcp` | 0.38s | 0.05s after stdin close | 2 JSON-RPC messages, 0 other lines | silent |
| `fantasy-data-mcp` | 0.37s | 0.05s after stdin close | 2 JSON-RPC messages, 0 other lines | silent |

All three exit `0`. The disabled one behaves identically to the two enabled
ones, which is the whole of what "packaged but not turned on" is claiming.

Launch is the cost. Warmed, an entry point takes 0.41s from exec to exit,
against the 40 to 90 ms per turn the stub scripts took, and almost all of it is
importing the SDK: a bare interpreter starts in 0.01s and
`from mcp.server.mcpserver import MCPServer` alone accounts for the rest.
OpenClaw starts every enabled server on every turn.

`serverInfo` carries the package version. The ESPN call returned
`{"status": "not_configured"}`, which is the state `NFR-OPS-009` requires
before an ESPN league has been supplied. That adapter reports the status from
whether an installation profile exists at `AGM_ESPN_PROFILE`, or at
`~/.local/state/agm/espn-profile.json` when that is unset; no such file existed
on this machine, and section 5 is what happens when one does.

**All three advertise `experimental`, `prompts`, `resources`, and `tools`,**
including the two that declare no tools at all. The SDK derives capabilities
from the request handlers its server class registers, and that class registers
the prompt and resource handlers unconditionally. Section 4 is what that costs.

### Stray output cannot reach the wire

A variant of the ESPN adapter carrying one extra tool that writes to standard
output through `print`, then again through `sys.stdout.write`, then logs a line
through the `logging` call `espn-fantasy`'s transport already makes on every
request:

```text
stdout: 2 JSON-RPC message(s), 0 non-protocol line(s)
stderr:
   a stray line written straight to stdout
   another one, unbuffered
   espn transport operation=x
```

The SDK's stdio transport points file descriptor 1 at standard error for the
duration of the session and serves the wire from a private duplicate, so the
three lines landed on stderr and the protocol stream stayed clean. The
transport telemetry that `espn-fantasy` emits per request is therefore already
on the correct stream, which matters because nothing in this repository routes
it there deliberately.

## 3. What OpenClaw makes of them

`openclaw config validate` accepts the repository configuration with the three
entry points on `PATH`. The only warning is about a source checkout's `pnpm`
dependencies and is unrelated.

`openclaw mcp status --verbose` lists all three with their launch commands and
the same 30000 ms connect and 60000 ms request timeouts the stub exercise
recorded. `openclaw mcp doctor` reports `ok` for all three and adds
`warning: server is disabled` against `fantasy-data`, which is never launched.

**Children are launched per turn and do not survive it.** Sampling four times a
second across a turn that called a tool, the two enabled adapters appeared
together for roughly half a second and then went, with 28 consecutive samples
of zero afterwards. This is the launch-and-retire behavior `NFR-OPS-008`
describes, now observed with the real adapters rather than with stubs. The idle
TTL remains **Untested** for the same reason as before: no child outlives its
turn to reach it.

## 4. Every server contributes four tools it never declared

With no per-server tool filter, `openclaw mcp probe --json` reported the two
enabled servers declaring one tool and zero tools, and then listed nine:

```text
espn-fantasy__espn_get_auth_status
espn-fantasy__prompts_get
espn-fantasy__prompts_list
espn-fantasy__resources_list
espn-fantasy__resources_read
fantasy-tools__prompts_get
fantasy-tools__prompts_list
fantasy-tools__resources_list
fantasy-tools__resources_read
```

A turn against a local OpenAI-compatible stub, recording the request body,
confirmed it at the wire rather than in a runtime report. The provider was sent
thirteen tools: those nine plus `memory_get`, `memory_search`, `message`, and
`session_status`.

**Derived:** OpenClaw synthesizes one tool per advertised capability method
rather than per served item. It listed `prompts_list` for servers holding no
prompts, and both servers contributed the same four regardless of their tool
count, `fantasy-tools` while declaring none.

The SDK offers no way to stop advertising. Its server class registers the
prompt and resource handlers in its constructor with no parameter to suppress
them, and capabilities are derived from which handlers are registered. Reaching
the lowlevel server class instead means hand-writing every tool schema, so the
filter is the layer that is actually available rather than the one that was
preferred.

A per-server `toolFilter` closes it. With
`exclude: ["prompts_*", "resources_*"]` on both, and
`include: ["espn_get_auth_status"]` on `espn-fantasy` as well, the same capture
recorded five tools:

```text
espn-fantasy__espn_get_auth_status
memory_get
memory_search
message
session_status
```

The probe and the provider request agree, which is the two-record standard the
earlier exercise set. The two keys are independent and both are optional, so the
exclusion is written the same way on every server while the positive allowlist
is added where there is something to allow. `include` alone would not have
served, since it takes at least one entry and two of the three servers have no
tool to name. Both take exact names or `*` globs, applied at listing.

This is `NFR-SEC-013`'s control working as written: the four are **absent**
from what the model was sent, not present and denied.

## 5. An MCP child inherits five environment variables

`NFR-OPS-011` puts installation-state and secret locations in environment
values, and the obvious reading, that the Gateway's environment is the child's,
is wrong.

A lab adapter whose one tool returns `sorted(os.environ)`, launched from a
Gateway started with `AGM_ESPN_PROFILE`, `XDG_STATE_HOME`, and a marker
variable all exported:

```text
HOME, LC_CTYPE, LOGNAME, PATH, PWD, SHELL, SHLVL, USER, __CF_USER_TEXT_ENCODING
```

None of the three exported variables is there. `PWD`, `SHLVL`, `LC_CTYPE`, and
`__CF_USER_TEXT_ENCODING` come from the exec rather than from the Gateway, so
the inherited set is `HOME`, `LOGNAME`, `PATH`, `SHELL`, and `USER`. `TERM` did
not appear, which the run having no terminal is enough to explain.

Measured end to end through the ESPN adapter with a profile file in place:
exporting `AGM_ESPN_PROFILE` to the Gateway left the tool reporting
`not_configured`, and declaring the same variable in that server's `env` block
made it report `unknown`.

So an adapter's configuration reaches it through `mcp.servers.<name>.env` or
not at all, and a default has to be reachable from those five. The ESPN
adapter's default is under `HOME` for that reason. This applies to every later
installation-state and secret path, including the ESPN credential bundle and
anything Fantasy Events is given.

## 6. An end-to-end call

With the filter in place, a turn in which the stub provider chose
`espn-fantasy__espn_get_auth_status` returned to the model:

```text
{"role": "tool", "content": "structuredContent:\n{\n  \"status\": \"not_configured\"\n}", "tool_call_id": "call1"}
```

OpenClaw renders a structured tool result as `structuredContent:` followed by
the JSON, so the shape a tool returns is what the model reads.

## 7. What this does not establish

- **A configured ESPN connection.** Nothing here supplied a league or
  credentials, so `unknown` is the only other status reachable and no ESPN
  request was made.
- **The Gateway path.** Every turn here ran through `openclaw agent --local`,
  the embedded runtime. The earlier exercise found the two identical for
  catalog purposes; that was not rechecked.
- **Sandboxed turns, and the session-scoped idle TTL.** Unchanged from the
  earlier record, and for the same reasons.
- **Longevity.** Every observation is single-turn, and the child counts come
  from one turn.
- **The real provider.** The catalog was captured against a stub, not against
  the subscription runtime.

## 8. Reproducing this

`docs/research/openclaw-capability-catalog-and-mcp.md` §13 carries the shell,
the scratch state directory, the four inspection commands, and the
loopback-provider recipe whose recorded request body is the effective catalog.
Four things are particular to this exercise:

- `just install` has to have run in this checkout, and `.venv/bin` has to be
  ahead on `PATH`, or the three entry points do not resolve;
- an `installation.json` has to sit beside the configuration, in the shape the
  sibling `README.md` gives;
- the scratch configuration is a copy of the repository's with the provider
  block replaced and the `$include` inlined, since include paths are confined to
  the directory holding the configuration; and
- returning a `tool_calls` completion from that endpoint on its first response,
  and a plain message afterwards, drives one full call through an adapter.

Section 2 needs no OpenClaw at all. Write the JSON-RPC messages to the entry
point's standard input, read the responses before closing it, and keep the two
output streams apart.

## 9. Revalidation triggers

- The pinned OpenClaw or `nix-openclaw` version moves.
- The `mcp` SDK version moves, since both the advertised capabilities and the
  file-descriptor diversion in section 2 are its behavior rather than ours.
- A tool is added to either enabled adapter, or Fantasy Data MCP is enabled.
- The per-server tool filters change.
- The ESPN installation profile's path or its environment variable changes.
