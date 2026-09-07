# OpenClaw effective capability catalog and MCP behavior

**Status:** Observation against the pinned release  
**Checked:** August 17, 2026  
**Related:** `NFR-SEC-013`, `NFR-SEC-014`, `NFR-SEC-015`, `NFR-OPS-008`,
`NFR-OPS-011`, ADR 0015, ADR 0019, ADR 0020, ADR 0024, ADR 0042,
`OQ-OPENCLAW-01`, `OQ-OPENCLAW-03`, `OQ-CONTEXT-07`, `AS-OPENCLAW-02`

What the pinned release puts in front of the model, what removes it, and how it
runs local stdio MCP servers. Everything here was observed on the date above
against OpenClaw 2026.7.1 (`2d2ddc4`) from the `nix develop .#openclaw` shell.
The release pin itself and its Telegram transport are recorded separately in
`docs/archive/openclaw-release-pin.md`.

## 1. How this was observed

A throwaway configuration was pointed at through `OPENCLAW_CONFIG_PATH`, with
state under `OPENCLAW_STATE_DIR` and a loopback Gateway on a non-default port
under token auth. Sandboxed runs used a Docker backend provided by Colima.

The catalog claims rest on **two independent records of what the model was
sent**. The first is a stub OpenAI-compatible endpoint registered through
`models.providers`, recording every request body it received; the `tools` array
of that request is the effective model-visible catalog by construction. The
second is the release's own per-session trajectory, whose `context.compiled`
record carries the system prompt, the messages, and the tool schemas, and
which is written for real providers where a stub cannot stand in. Section 9
compares the two and they agree.

Two supporting pieces:

- **Three stub stdio MCP servers.** Standard-library Python scripts speaking
  JSON-RPC over stdin and stdout, standing in for the ESPN Fantasy, Fantasy
  Tools, and Fantasy Data adapters. Each logs its own process events, and two
  deliberately write non-protocol noise, one to stdout and one to stderr.
- **The Gateway's own inspectors**: `tools.catalog`, `tools.effective`, and
  `tools.invoke` over the WebSocket protocol, plus `openclaw mcp probe`,
  `openclaw mcp doctor`, `openclaw skills check`, and `openclaw sandbox
  explain`. These are runtime reports rather than wire evidence, and section 7
  shows where one of them disagrees with the wire.

Stub MCP servers are the limit of this exercise on the tool side. The provider
side was exercised against the real ChatGPT/Codex subscription runtime as well,
which section 9 records, and the Telegram channel in section 10. Section 12
says what remains.

Every claim below is **Observed** against the pinned release unless it carries
a different state, in the vocabulary `docs/research/README.md` sets out. Claims
taken from the release's shipped documentation, or derived rather than seen
directly, are marked where the reader meets them.

## 2. What the release ships

`tools.catalog` reports 42 tool entries in 13 groups for the default agent:

| Group | Tools |
| --- | --- |
| `fs` | `read`, `write`, `edit`, `apply_patch` |
| `runtime` | `exec`, `process`, `code_execution` |
| `web` | `web_search`, `web_fetch`, `x_search` |
| `memory` | `memory_search`, `memory_get` |
| `sessions` | `sessions_list`, `sessions_history`, `sessions_send`, `sessions_spawn`, `sessions_yield`, `subagents`, `session_status` |
| `ui` | `browser`, `canvas` |
| `messaging` | `message` |
| `automation` | `heartbeat_respond`, `cron`, `gateway` |
| `nodes` | `nodes` |
| `agents` | `agents_list`, `get_goal`, `create_goal`, `update_goal`, `update_plan`, `skill_workshop` |
| `media` | `image`, `image_generate`, `music_generate`, `video_generate`, `tts` |
| `plugin:file-transfer` | `dir_fetch`, `dir_list`, `file_fetch`, `file_write` |
| `plugin:ollama` | `node_inference` |

This is an inventory of what the build can register, not of what any run
registers. Fewer tools exist in a given turn, depending on which plugins loaded
and what the provider supports.

The inventory's provenance labels are also not a reliable guide to ownership.
It marks `memory_search` and `memory_get` as core, but both disappear when
plugin loading is off. **Derived:** the bundled `memory-core` plugin owns them.
The disappearance is observed; the ownership is the reading of it.

Nine bundled plugins load by default: `bonjour`, `browser`, `canvas`,
`device-pair`, `file-transfer`, `memory-core`, `ollama`, `phone-control`, and
`talk-voice`. Two of them matter beyond the catalog. `file-transfer`
contributes a filesystem write path that is not in `group:fs`, so a denial
written against the core group does not reach it. And `bonjour` advertises the
Gateway on the local network at startup, which is service behavior rather than
a model capability but is on by default.

## 3. The effective catalog under a positive allowlist

The tool policy that produced the catalog below:

```json
{
  "tools": {
    "profile": "minimal",
    "alsoAllow": ["bundle-mcp", "message", "memory_search", "memory_get"],
    "deny": [
      "group:runtime", "group:fs", "group:web", "group:ui", "group:automation",
      "group:nodes", "group:agents", "group:media", "browser", "canvas",
      "cron", "gateway", "subagents", "sessions_spawn", "skill_workshop",
      "tool_search", "dir_fetch", "dir_list", "file_fetch", "file_write",
      "node_inference"
    ]
  },
  "plugins": { "enabled": true },
  "agents": { "defaults": { "skills": [], "sandbox": { "mode": "off" } } }
}
```

Alongside it, four `mcp.servers` entries: three enabled stdio servers declaring
four, three, and one tool, the first carrying a `toolFilter.include` of three
names and the second a `toolFilter.exclude` of one, plus a fourth entry with
`enabled: false`. The provider stub is a `models.providers` entry with
`api: "openai-completions"` and a loopback `baseUrl`.

That configuration put exactly ten tools in the provider request:

```text
espn-fantasy__league_status
espn-fantasy__matchup_get
espn-fantasy__roster_get
fantasy-data__weekly_report_fetch
fantasy-tools__lineup_optimize
fantasy-tools__waiver_score
memory_get
memory_search
message
session_status
```

`session_status` is there without appearing in the allowlist: the `minimal`
profile carries it, while removing its six `sessions_*` siblings. The allowlist
does not account for the whole catalog on its own.

The same capture ran identically through the Gateway and through the CLI's
embedded runtime.

**This is a lab policy rather than the deployed one.** ADR 0049 has since
changed the tool policy, and `docs/archive/openclaw-shipped-catalog.md` runs
`openclaw/config/openclaw.json` itself: seven tools, differing from the ten
here by `read` and `edit` and by which MCP servers have tools to contribute.

Absent from that request, which is the observation `NFR-SEC-013` calls for:
every shell and process tool, every filesystem read and mutation tool, web
search and fetch, the browser and canvas, `cron` and `gateway`, `nodes`, the
subagent and session tools other than `session_status`, `skill_workshop` and
the goal and plan tools, the media tools, and the file-transfer and inference
tools the bundled plugins contribute. No tool-search tool appeared in any
capture, and none exists in the section 2 inventory: `tools.toolSearch` is a
separate feature toggle left at its default rather than a tool the policy
removed.

**The removal audit is a partial record.** The Gateway logs one line per policy
step:

```text
[agents/tool-policy] tool policy removed 23 tool(s) via tools.profile (minimal):
agents_list, apply_patch, create_goal, cron, edit, exec, gateway, get_goal,
nodes, process, read, sessions_history, sessions_list, sessions_send,
sessions_spawn, sessions_yield, skill_workshop, subagents, tts, update_goal,
web_fetch, web_search, write
```

That line names the profile step alone, and only for tools registered in that
run. `browser`, `canvas`, `code_execution`, `x_search`, `heartbeat_respond`,
`update_plan`, and four of the five media tools were named by no audit line in
any configuration tried, so their absence from the request is not evidence that
the tool policy removed them. Only the provider request shows the whole result.

Representative negative operations through `tools.invoke` returned `not_found`
with the message `Tool not available: <name>` for `exec`, `web_search`, `read`,
`canvas`, `image_generate`, `sessions_list`, and `file_write`, and for both an
MCP tool hidden by a per-server filter and one belonging to a disabled server.

## 4. Three near misses, and the configuration that avoids them

Each was measured by changing one thing and recapturing.

**`bundle-mcp` in the allowlist is load-bearing.** Removing that one entry
dropped the catalog from ten tools to four: every MCP tool disappeared. This is
worth stating because the Gateway warns that the entry is unrecognized, in a
message that reads as though it were inert:

```text
tools.profile (minimal) allowlist contains unknown entries (bundle-mcp,
file_write). These entries won't match any tool unless the plugin is enabled.
```

The warning fires at policy-resolution time, before MCP tools are known.
`file_write` appears in it only because the line was triggered by a
`tools.invoke` call naming that tool, and that path adds the requested name to
the allowlist it evaluates. Neither entry is inert.

**`group:plugins` in the deny list takes MCP with it.** Configured MCP servers
surface as plugin-owned tools under the `bundle-mcp` plugin id, and deny beats
allow, so denying the group left `message` and `session_status` alone.

**`plugins.enabled: false` removes the memory tools.** With plugin loading off,
`memory_search` and `memory_get` vanished from the catalog even though both were
explicitly allowlisted, because `memory-core` is a bundled plugin. That is the
capability `NFR-SEC-014` retains deliberately, so switching plugin loading off
as a blanket control costs something the design asks for.

**Naming the plugin-owned tool ids in `tools.deny` avoided all three.** With
`dir_fetch`, `dir_list`, `file_fetch`, `file_write`, and `node_inference`
denied and plugin loading left on, the capture kept all six MCP tools and both
memory tools, and the operator invoke path closed as well.

**The profile alone did not close the operator invoke path.** With plugins
loaded and no denial naming them, `tools.invoke` calls for `file_write`,
`dir_list`, and `file_fetch` reached the plugin's own code and failed there with
`node required`, while every core tool the same profile removed returned
`not_found`. This is not a model escape: `tools.invoke` requires an
operator-scoped Gateway connection, which is a different trust boundary. It
matters because `NFR-SEC-013` treats absence as the control, and absence from
the model catalog turned out not to imply absence from the runtime.

## 5. Sandboxing removes almost everything the allowlist grants

Sandboxing is a second gate, applied only to sandboxed sessions, and its default
allowlist has nothing to do with the tool policy above.

**The image must be built first.** With `sandbox.mode: "all"` and a working
Docker backend, every turn failed with `Sandbox image not found:
openclaw-sandbox:bookworm-slim`. The release refuses to substitute plain
`debian:bookworm-slim`, because its own image carries `python3` for the sandbox
write and edit helpers, and it names the build recipe in the error. A host that
enables sandboxing has to build that image as a provisioning step.

**With the image built and the gate at its default, the catalog collapsed from
ten tools to one.** Only `session_status` survived. Every MCP tool went, and so
did `message` and both memory tools, because the default
`tools.sandbox.tools.allow` is a coding-shaped list:

```text
exec, process, read, write, edit, apply_patch, image, sessions_list,
sessions_history, sessions_send, sessions_spawn, sessions_yield, subagents,
session_status
```

This is worse than the shipped documentation's warning, which mentions MCP
tools. The messaging tool `NFR-SEC-014` retains so that suppressed-delivery
turns can speak is also absent, and nothing in the tool policy hints at it: the
turn succeeds and simply has no tools.

**Naming the same entries in the sandbox gate restored all ten.** With
`tools.sandbox.tools.alsoAllow` set to `bundle-mcp`, `message`, `memory_search`,
and `memory_get`, the sandboxed capture matched the unsandboxed one exactly. So
the deployed configuration needs the retained surface written twice, once in
`tools` and once in `tools.sandbox.tools`, and the two lists have to stay in
agreement with nothing enforcing it.

**The stdio MCP children stay on the host.** During sandboxed turns the children
ran with host process ids, host working directories, and host log writes, while
a separate `openclaw-sbx-agent-main-*` container ran alongside. Sandboxing
isolates the agent's own execution surface rather than the adapters, so an
adapter keeps host network egress even though the sandbox default is
`network: "none"`. For the ESPN adapter that is the difference between working
and not.

Sandboxing cost 2,189 characters of system prompt over the same configuration
unsandboxed.

## 6. Skills

With `agents.defaults.skills: []`, `openclaw skills check` reported:

```text
Total: 64
Eligible: 28
Visible to model: 0
Excluded by agent allowlist: 28
```

An empty per-agent allowlist is therefore sufficient to produce a zero-skill
catalog. Naming one project skill in `agents.defaults.skills` then produced
`Visible to model: 1` with 30 eligible bundled skills still excluded, so the
allowlist selects rather than merely suppresses.

What reaches the model is metadata only. The skill appears inside an
`<available_skills>` block as its name, its description, and the absolute path
of its `SKILL.md`, and the prompt instructs the model to read that file before
using the skill. The body never appeared in any capture, and sending the skill's
slash command through `openclaw agent` passed the text to the model verbatim
rather than expanding it. A deployed agent whose catalog has no filesystem read
tool therefore gets the skill's existence and description but no route to its
content; whether a channel-level command handler expands it was not tested. One
small skill cost 1,355 characters of system prompt.

## 7. MCP behavior

**Three definitions coexist.** Three `mcp.servers` entries launched three
distinct child processes and contributed tools under `<server>__<tool>` names.
A definition with `enabled: false` was reported as disabled by
`openclaw mcp status` and `openclaw mcp doctor`, and was never launched.

**Per-server filters apply at listing.** `toolFilter.include` on a server
declaring four tools exposed three; `toolFilter.exclude` on a server declaring
three exposed two. `openclaw mcp probe --json` reports both the exposed count
and a `filteredTools` count, so the filter is observable without a model.

**Launch context is honored.** `command` resolved through `PATH` rather than an
absolute path, `cwd` was the child's working directory, and per-server `env`
entries reached only their own child. This is the shape `NFR-OPS-011` requires
of the portable configuration.

**Children are short-lived, and nothing accumulated.** A turn spawned every
enabled server, initialized, listed tools, and closed stdin at the end of the
run, roughly 40 to 90 milliseconds per turn in this lab. A turn that actually
called a tool kept the child through `tools/call` and closed it with the rest.
Between turns no child survived, and polling for twelve seconds after a turn
found none. This is the launch-and-retire behavior `NFR-OPS-008` describes.
`tools.effective` reflects it, and disagrees with the wire because of it:
between turns it returns the core tools plus an `mcp-not-yet-connected` notice,
since it projects a warm catalog and never connects one itself. It is not
usable as a standalone check that MCP tools are present.

**Defaults observed:** connect timeout 30000 ms, request timeout 60000 ms, and
`mcp.sessionIdleTtlMs`, which the schema documents as 10 minutes for
session-scoped runtimes. That last figure is **Untested**: the idle TTL was
never reached, because no child outlived its turn, so nothing here bears on
session-scoped runtime cleanup.

**Stdout noise did not break the session.** A server that wrote a non-protocol
line to stdout before its first response still listed and served its tools. The
MCP specification's protocol-only rule for stdout is still the one to build
against, but a stray line is not fatal at this pin.

**Stderr surfaces only at `trace`.** A diagnostic line written to a child's
stderr appeared in no log at `info`, which is the default, and none at `debug`.
At `--log-level trace` it appears in both the console and the file log, tagged
`bundle-mcp:<server>:`. Adapter diagnostics are therefore captured but invisible
at any level a host would normally run.

**End to end**, a turn in which the model chose `espn-fantasy__roster_get`
reported `toolSummary: calls 1, failures 0` and returned the child's result.

## 8. Context size

Measured as the system prompt sent to the provider:

| Configuration | Tools | System prompt |
| --- | ---: | ---: |
| Release-seeded workspace, bootstrap enabled | 7 | 23,279 to 24,216 characters |
| Project-owned `AGENTS.md`, `skipBootstrap: true`, optional files skipped | 7 | 11,175 characters |
| The same, plus one more MCP server and both memory tools | 10 | 11,604 characters |
| The same, plus one allowlisted project skill | 10 | 12,959 characters |
| The same, sandboxed | 10 | 13,793 characters |
| The same, through the Codex subscription runtime | 10 | 16,158 characters |
| The same, delivered from a Telegram direct message | 10 | 16,564 characters |

The seven-tool rows carry five MCP tools, `message`, and `session_status`; the
ten-tool row adds a sixth MCP tool and the two memory tools. The first row is a
range because it was measured across runs that differed only in which stock
workspace directory was in play.

Tool schemas were 5,651 bytes of the 17,748-byte ten-tool request, and 3,811
bytes of a 27,979-byte seven-tool request against the seeded workspace. So the
workspace scaffolding is the largest component while it is present, and once it
is replaced the tool schemas become roughly a third of the request rather than
a seventh of it.

The release seeds a stock personal-assistant workspace into whatever directory
`agents.defaults.workspace` names when that directory is empty: `AGENTS.md`,
`SOUL.md`, `IDENTITY.md`, `USER.md`, `TOOLS.md`, `BOOTSTRAP.md`, and
`HEARTBEAT.md`, all of which it then injects, along with a `Bootstrap Pending`
section. Root `MEMORY.md`, which
`docs/archive/openclaw-purpose-built-workspace-and-memory.md` lists among the
recognized bootstrap files, was not among the seeded files; whether it is
injected when present was not tested. Seeding did not overwrite an `AGENTS.md`
that was already there.

Setting `OPENCLAW_STATE_DIR` does not move the workspace: it defaults to
`~/.openclaw/workspace` and is selected by `agents.defaults.workspace`, which
the NixOS module in section 11 does not set and which `NFR-OPS-011` does not
enumerate. A host configured from the module options alone therefore starts with
the seeded workspace that ADR 0019 replaces.

Bootstrap caps at this pin, which is the set `NFR-OPS-011` refers to:
`bootstrapMaxChars` defaults to 20000 per file and `bootstrapTotalMaxChars` to
60000 across all injected files, which settles the 60000-versus-150000
discrepancy left open in `docs/research/agent-memory-structures.md` §5 in favor
of 60000. That record also describes over-budget truncation as silent, while
this pin's schema defaults `bootstrapPromptTruncationWarning` to `always`.
Truncation was not exercised here;
`docs/archive/openclaw-assembled-context-and-route-budget.md` §4 has since run
it and found the injected copy announcing the cut four separate ways, which
settles the disagreement in favor of the schema.

## 9. The real Codex subscription runtime

Everything above was captured through a stub provider. The same configuration
was then run against the owner's ChatGPT/Codex subscription, and **the catalog
did not change**: the trajectory's `context.compiled` record for a
`gpt-5.6-sol` turn through `openai-chatgpt-responses` carried the same ten
tools, in the same order, that the stub received.

| | Stub `openai-completions` | Codex `openai-chatgpt-responses` |
| --- | ---: | ---: |
| Tools | 10 | 10 |
| Tool schemas | 5,651 bytes | 5,226 bytes |
| System prompt | 11,604 characters | 16,158 characters |

The runtime adds roughly 4,500 characters of its own preamble, which is the
only material difference and belongs in any context budget built on the
section 8 figures.

**Getting there took configuration the provider plugin normally writes, and the
package cannot write it.** The sequence is worth recording because each step
failed in a way that named the next one:

1. The `openai` plugin loads (`openclaw plugins list` reports `status: loaded`),
   but `models.providers["openai"]` stays empty, so a turn fails with an error
   naming the missing registration.
2. `openclaw models set` refuses to add it: the package sets
   `OPENCLAW_NIX_MODE=1` and treats the configuration as immutable, listing
   setup, onboarding, update, plugin install, and doctor repair as blocked.
3. Registering it by hand with the default adapter fails auth:
   `openai-responses` rejects an OAuth profile and asks for an API key.
   `openai-chatgpt-responses` is the adapter that accepts subscription auth.
4. With that adapter, `gpt-5.6` and `gpt-5.3-codex` both return a bare `400`
   with an empty body. The plugin's `OPENAI_CODEX_DEFAULT_MODEL` is
   `openai/gpt-5.6-sol`, read from the build and then confirmed by a completed
   turn. **Inferred:** that the backend accepts only its own models, which
   reads two rejections and one success rather than enumerating the set.

The registration that works, which the portable configuration has to carry
because nothing else will write it:

```json
{
  "models": {
    "providers": {
      "openai": {
        "baseUrl": "https://chatgpt.com/backend-api/codex",
        "api": "openai-chatgpt-responses",
        "models": [{ "id": "gpt-5.6-sol", "name": "gpt-5.6-sol" }]
      }
    }
  }
}
```

That block carries no runtime key, so the embedded runtime this section observed
followed from the base URL above rather than from anything stated.
`docs/archive/openclaw-agent-runtime-selection.md` records the declaration the
configuration has since added.

The stored OAuth profile carries `accountId` and `chatgptPlanType`, which is
where the workspace chosen at login lands, and an access token that expired ten
days out. `openclaw models status` reports the plan, the remaining quota, and
the window it resets in.

**The login itself needs a terminal.** `openclaw models auth login` refuses to
run without an interactive TTY and points at
`openclaw models auth paste-token` for automation; a `--device-code` flag and an
`openai-device-code` auth choice exist as the headless alternatives, neither
exercised here. A provisioning path that never attaches a terminal therefore
cannot complete this login as run above, which bears on what a rebuild costs
under `AS-OPENCLAW-04`.

Two smaller observations from the same runs. The `codex-supervisor` plugin ships
disabled. Enabling it changed nothing about the route, which still went through
the `openai-chatgpt-responses` transport with a
`boundary-aware:openai-chatgpt-responses` stream strategy, meaning the embedded
runtime rather than a native Codex harness. It does register five tools of its
own, `codex_endpoint_probe`, `codex_session_interrupt`, `codex_session_read`,
`codex_session_send`, and `codex_sessions_list`, all of which the `minimal`
profile then removed. And the subscription model arrived
carrying `thinking=medium` where the stub model ran `thinking=off`, so reasoning
effort is a property of the selected model rather than a global default. Running `openclaw onboard` with Nix mode disabled is a dead end: it
downloads an `openclaw-codex` npm plugin into the state directory at runtime,
then reports that the installed plugin "did not expose auth choice codex".
Nothing in this path needed it.

### The trajectory is an assembled-context artifact

Every session writes `<session>.trajectory.jsonl` beside the transcript without
being asked. Its `context.compiled` record carries the compiled system prompt,
the messages, and the tool schemas, tagged with provider, model id,
model API, and transport; `/export-trajectory` packages a redacted bundle of the
same material. The shipped documentation describes it as recording "the prompt,
system prompt, and tools sent to the model".

This bears on `OQ-CONTEXT-07`, which asks what mechanism produces the assembled
context and whether it shows what was sent rather than what was intended. The
trajectory is the runtime's own record rather than a build-side reconstruction,
and it needs no provider cooperation, which is what makes it usable against a
subscription endpoint. It is still the runtime's view at compile time rather
than the bytes on the wire, so it is a candidate for that question rather than
its answer. `docs/archive/openclaw-assembled-context-and-route-budget.md` took
both halves up: the trajectory does reveal a truncated bootstrap file, because
truncation announces itself at this pin, and it truncates nested tool schemas at
depth 6, which is why the schemas above are not recorded in full.

## 10. The Telegram channel

The last dimension `OQ-OPENCLAW-03` names. A throwaway bot, the owner's own
Telegram account, and the same tool policy as everything above.

**The catalog does not change.** A turn delivered from a Telegram direct
message compiled the same ten tools as the CLI and Codex captures. The session
key was `agent:main:main`, so the main session was established from the inbound
message, which is the ordering `AS-OPENCLAW-07` wants. The system prompt grew by
about 400 characters of channel context, to 16,564.

**Pairing bootstraps the owner, and then cannot persist him.** With
`dmPolicy: "pairing"` (the default), an unknown sender's first message is
answered with a refusal, the sender's own Telegram id, a pairing code, and the
exact command to approve it, which is the first-contact behavior `NFR-OPS-009`
asks a fresh deployment for. `openclaw pairing approve` then reports the sender
approved and immediately fails:

```text
Approved telegram sender <id>.
Config is managed by Nix (`OPENCLAW_NIX_MODE=1`), so OpenClaw treats
openclaw.json as immutable.
```

The approval wants to append the sender to `channels.telegram.allowFrom`, and
the immutable-configuration posture forbids it. The configuration was verified
unchanged afterwards. So the pairing bootstrap `AS-OPENCLAW-06` assumes does not
complete on a Nix-managed host: the owner's identity has to arrive in the
configuration by another route, which is what `NFR-OPS-011` already requires by
keeping the command-owner allowlist among the installation-specific values
supplied from outside. Setting `dmPolicy: "allowlist"` with `allowFrom`
populated works and needs no pairing.

**The messaging tool is not confined to the owner's conversation.**
`NFR-SEC-014` allowlists it so suppressed-delivery turns can speak, and requires
its targeting scope be confirmed. Confirmed, and it is broad. With a channel
configured the tool's schema grows from 1,873 bytes to 4,875, and its `target`
parameter documents itself as accepting a "Telegram chat id/@username" among
other providers' address forms, alongside `targets`, `channelId`, `chatId`,
`userId`, and `guildId`, and actions for delete, edit, poll, react, and topic
management.

Two settings narrow it, and only one of them narrows the catalog:

- `tools.message.actions.allow: ["send"]` is a real schema reduction. The tool
  drops to 2,517 bytes and 31 parameters, the per-provider id parameters
  disappear, the description reduces to "Supports actions: send", and a `delete`
  invocation is refused.
- `tools.message.crossContext.allowWithinProvider: false` changes nothing the
  model can see. `target`, `targets`, and `channel` remain, and the parameter
  description still advertises arbitrary chat ids.

A dry-run send addressed to a chat id other than the owner's was accepted with
that setting off. **Untested:** whether a real send would be refused, since a
dry run may not reach the cross-context check, and testing it properly means
delivering a message to a chat that is not the owner's.

Either way, the addressing surface stays in the model-visible schema, so
confinement here is invocation-time rather than absence. `NFR-SEC-013` says that
is not a substitute, which leaves a gap for the deployed configuration to close
rather than a setting to copy.

**Two readings here are superseded by ADR 0066**, which measured the untested
send and the cross-context setting: the reach is the set of chats the bot is in
rather than what the schema advertises, and the setting does refuse, but not on
the turns the tool is allowlisted for. That record is the current statement.

## 11. Configuration mechanism

`OPENCLAW_CONFIG_PATH` pointing at an arbitrary file outside the state
directory was honored by every command and by the Gateway, which announced
`running in Nix mode (config managed externally)`. A configuration file with
mode 444 ran a full turn without complaint, was unmodified afterwards, and
produced no backup file beside it. An invalid file refused to start the Gateway
and named the offending key rather than starting degraded.

The NixOS module's `configFile` option installs a repository-carried file rather
than generating one, which `docs/archive/openclaw-release-pin.md` §3 already
records. Three details it does not carry: the unit also receives
`OPENCLAW_STATE_DIR`, `configPath` defaults to `/etc/openclaw/openclaw.json` and
must be under `/etc`, and the installed file is mode 0644. That last one is a
further reason installation values stay outside the file. The workspace option
in section 8 is not among what the module sets.

## 12. What this does not establish

- **Delivery modes.** Section 10 covers one inbound direct message. Suppressed
  delivery, cron-driven and event-driven turns, and group rejection are
  untouched, so `AS-OPENCLAW-01` is only partly addressed.
- **Other providers and models.** Section 9 covers one subscription model,
  `gpt-5.6-sol`. `tools.byProvider` can filter per provider or per model, so a
  different route is not covered by that capture.
- **The real adapters.** Stub servers, not the project's MCP servers, and no
  ESPN traffic. `docs/archive/openclaw-mcp-adapter-packaging.md` reruns the
  parts that depend on the server against the project's own adapters; ESPN
  traffic is still untouched there.
- **Sandbox variants beyond `mode: "all"`.** Section 5 covers one mode with
  `workspaceAccess: "ro"` and the default image. `non-main` scoping, workspace
  mounts, and bind configuration were not exercised.
- **Session-scoped MCP runtimes, scheduling, memory, and compaction.** No child
  outlived its turn, so the idle TTL path is untested; absence of the `cron`
  tool from the catalog says nothing about the scheduler, which
  `docs/archive/openclaw-agent-facing-scheduler.md` has since taken up; and the
  memory tools were observed as catalog entries rather than exercised.
- **Longevity.** Every observation is single-turn.

For `OQ-CONTEXT-07`, the provider-side capture used here is the floor candidate
that record names, and it worked without any cooperation from OpenClaw. The
release also ships an `openclaw proxy` debug proxy, which was not exercised.

## 13. Reproducing this

Inside `nix develop .#openclaw`, with `OPENCLAW_CONFIG_PATH` pointed at a
scratch configuration carrying the section 3 blocks and `OPENCLAW_STATE_DIR` at
a scratch directory. Set `gateway.auth.mode` to `token`: under `none` the CLI's
write-scope upgrade is refused and `openclaw agent` falls back to the embedded
runtime without saying so, which silently captures a path the deployment does
not use.

```console
$ openclaw config validate
$ openclaw mcp status --verbose
$ openclaw mcp doctor
$ openclaw mcp probe --json
$ openclaw gateway run --port 19171
$ openclaw gateway call tools.catalog --params '{"agentId":"main"}' --json
$ openclaw gateway call tools.effective --params '{"sessionKey":"agent:main:x"}' --json
$ openclaw gateway call tools.invoke --params '{"name":"exec","args":{},"sessionKey":"agent:main:x"}' --json
$ openclaw skills check
$ openclaw sandbox explain --json
```

The effective catalog itself comes from one of the two records in section 1:
either run a turn against a local OpenAI-compatible stub and read the `tools`
array of the recorded request, or run it against any provider and read the
`context.compiled` record of
`<state>/agents/<agent>/sessions/<session>.trajectory.jsonl`. The trajectory is
the only one of the two that works against a subscription endpoint.

For the Codex route, the configuration needs the section 9 registration block,
and the model must be a Codex model or the backend returns a bare 400.

Sandboxed runs need a Docker backend on `PATH` with `DOCKER_HOST` pointing at
it, and the `openclaw-sandbox:bookworm-slim` image built beforehand from the
recipe the release prints when it is missing.

## 14. Revalidation triggers

- The pinned OpenClaw or `nix-openclaw` version moves.
- A plugin, skill, or MCP server is added to the deployed configuration.
- The model provider, the runtime adapter, or the Codex model id changes.
- The sandbox mode, its tool gate, or its image changes.
- The channel set, its policies, or `tools.message` confinement changes.
- The tool profile, allowlist, or deny list is edited.
- The workspace contents, `skipBootstrap`, or the bootstrap caps change, since
  the section 8 figures depend on all three.
