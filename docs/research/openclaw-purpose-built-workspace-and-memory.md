# OpenClaw purpose-built workspace and memory evidence

**Status:** Design-time evidence; revalidate against the pinned release  
**Checked:** July 27, 2026  
**Related:** ADR 0014, ADR 0018, ADR 0019, `OQ-OPENCLAW-01`,
`OQ-STATE-01`, and `OQ-STATE-02`

## 1. Purpose-built agent precedent

OpenClaw supports dedicated agents with separate workspaces, session stores,
channel bindings, sandbox/tool policies, skills, MCP servers, and scheduled
work. Its standing-orders guidance describes persistent automated programs in
terms of scope, triggers, approval gates, escalation, and explicit
prohibitions. Those stable primitives fit this product without using a coding
harness or a general personal-assistant workspace.

OpenClaw also exposes experimental Claw packages that can describe a new
agent's configuration, workspace sidecars, skills, plugins, MCP servers, and
cron jobs. The facility is explicitly experimental and is not an appropriate
initial deployment authority over the existing Git/Nix design.

Evidence:

- [OpenClaw agents and routing](https://docs.openclaw.ai/multi-agent)
- [Per-agent sandbox and tool policy](https://docs.openclaw.ai/tools/multi-agent-sandbox-tools)
- [OpenClaw automation guide](https://docs.openclaw.ai/automation)
- [Standing orders](https://docs.openclaw.ai/automation/standing-orders)
- [Experimental Claws](https://docs.openclaw.ai/cli/claws)

## 2. Bootstrap workspace behavior

The embedded runtime builds an OpenClaw-owned system prompt for every run.
For non-Codex harnesses, recognized workspace bootstrap files compose into
that prompt. The standard file set includes `AGENTS.md`, `SOUL.md`,
`TOOLS.md`, `IDENTITY.md`, `USER.md`, `HEARTBEAT.md`, `BOOTSTRAP.md`, and
root `MEMORY.md`.

The generic `AGENTS.md` template is a personal-assistant starting point. It
encourages broad memory capture, editing workspace instructions and skills,
generic group-chat behavior, proactive heartbeats, and other activity that is
not suitable for this product. It is user-editable rather than an immutable
runtime contract and can be replaced by a pre-seeded workspace.

Evidence:

- [OpenClaw system prompt](https://docs.openclaw.ai/concepts/system-prompt)
- [Agent runtime and bootstrap files](https://docs.openclaw.ai/agent)
- [Agent workspace](https://docs.openclaw.ai/agent-workspace)
- [Generic `AGENTS.md` template](https://docs.openclaw.ai/reference/templates/AGENTS)

## 3. Filesystem enforcement

OpenClaw's top-level `workspaceAccess` modes are coarse: no host workspace,
read-only workspace, or read/write workspace. The sandbox supports custom
bind mounts with read-only or read/write modes. Unix ownership and
systemd/NixOS filesystem policy can add enforcement outside the prompt.

Because a writable parent directory can permit replacement of a nominally
read-only file, implementation must test the assembled view rather than rely
on file mode alone. The target is immutable bootstrap files and skills plus
one individually writable `MEMORY.md`. OpenClaw state/index files remain in
the separate runtime state directory.

Evidence:

- [OpenClaw sandboxing](https://docs.openclaw.ai/gateway/sandboxing)
- [OpenClaw security guidance](https://docs.openclaw.ai/gateway/security)

## 4. Memory behavior

OpenClaw stores memory as Markdown. Root `MEMORY.md` is the curated,
always-present long-term layer for the embedded non-Codex runtime. Dated
`memory/YYYY-MM-DD*.md` notes are normally retrieved on demand, except for
recent-note priming after reset. `memory_search` and `memory_get` are retrieval
tools; the agent writes Markdown through ordinary file tools.

The bundled `session-memory` hook writes a recent transcript excerpt to a dated
memory file on `/new` or `/reset`. It is **not** separately enabled, as an
earlier revision of this document said: against the pinned release it runs
unless an entry disables it, which
`docs/research/openclaw-workspace-write-path.md` §8 records. Dreaming
**defaults to enabled** under `plugins.entries.memory-core.config.dreaming`
and must be positively disabled; an earlier revision of this document
incorrectly described it as opt-in. Neither is required for root `MEMORY.md`.

`USER.md` is a built-in directive layer rather than an unused file. See
`docs/research/agent-memory-structures.md` and ADR 0027.

Memory search can deliberately use full-text search only with provider
`none`, avoiding an embedding API dependency. This is sufficient for the
initial small open-memory file even though normal runs already receive its
bounded contents.

Evidence:

- [Memory overview](https://docs.openclaw.ai/concepts/memory)
- [Memory search](https://docs.openclaw.ai/concepts/memory-search)
- [Bundled hooks and `session-memory`](https://docs.openclaw.ai/automation/hooks)

## 5. Pre-compaction memory flush

Automatic memory flush is context-usage based, not time based. It runs once
per compaction cycle near the compaction threshold and is enabled by default
for writable embedded workspaces. Current configuration supports custom user
and system prompts. The default prompt names dated memory, so a single-file
design must override it.

The initial product prompt should direct the flush to read and minimally
update only `MEMORY.md` when the conversation contains qualifying sparse
memory, and otherwise return the silent no-op token. The optional
transcript-byte force trigger remains disabled.

Evidence:

- [Compaction and memory-flush reference](https://docs.openclaw.ai/reference/session-management-compaction)
- [Compaction overview](https://docs.openclaw.ai/compaction)

## 6. Pinned-release validation

Before enabling open-memory writes:

1. Inspect the actual injected bootstrap files and their sizes.
2. Prove that `AGENTS.md`, `SOUL.md`, skills, and other repository paths reject
   write, replace, rename, and deletion attempts.
3. Prove that `USER.md` and `MEMORY.md` can be read and minimally edited, and
   that injected size equals raw size for every bootstrap file.
4. Prove that no dated memory, `DREAMS.md`, or session-memory output appears.
5. Trigger a pre-compaction flush with and without qualifying content.
6. Confirm the flush updates only `MEMORY.md`, preserves existing entries, and
   remains silent when no update qualifies.
7. Confirm keyword-only memory configuration makes no embedding API calls.
8. Back up, restore, and inspect the mutable memory file without exposing it
   through logs or diagnostics.
