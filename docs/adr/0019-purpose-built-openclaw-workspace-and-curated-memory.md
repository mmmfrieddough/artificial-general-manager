# ADR 0019: Use a purpose-built immutable OpenClaw workspace with one curated open-memory file

**Status:** Accepted  
**Date:** July 27, 2026

## Context

OpenClaw's starter workspace is designed for a general personal assistant. Its
default `AGENTS.md` encourages the agent to evolve workspace instructions,
tool notes, skills, heartbeat behavior, documentation, and memory. The default
memory workflow combines an always-present `MEMORY.md` with dated working
notes, optional reset-time transcript capture, and optional memory promotion.

This product is instead a purpose-built automated fantasy manager with a
versioned policy and skills baseline. The deployed agent must not rewrite its
authority, safety rules, procedures, or generic product behavior. Current
fantasy state, operational workflow state, and action-sensitive owner
constraints also have explicit authoritative homes.

There is still value in a small amount of informal owner- and league-specific
memory. Examples include an owner request to watch for a kind of opportunity
or a tentative observation about a manager that is not yet suitable for a
structured field. There is no expected stream of useful daily journal
material.

## Decision

Configure an ordinary dedicated OpenClaw agent using the stable agent,
workspace, standing-order, skill, MCP, scheduling, event, sandbox, and tool
policy facilities. Do not depend on the experimental Claw packaging facility
initially; Nix and Git remain the authoritative packaging and deployment
mechanisms.

Pre-seed the workspace declaratively and disable the starter bootstrap ritual.
Replace the stock `AGENTS.md` completely. The initial bootstrap-file policy is:

- `AGENTS.md`: required, concise, repository-controlled, and read-only. It
  contains the operating contract, authority ordering, standing authority,
  approval boundaries, state-refresh rules, memory policy, failure/escalation
  behavior, and prohibition on self-modification.
- `SOUL.md`: required but short, repository-controlled, and read-only. It
  contains conversational personality and decision-making posture, not unique
  safety or authorization rules.
- `IDENTITY.md`: optional and read-only if a distinct product identity is
  selected.
- `USER.md` and `TOOLS.md`: unused initially. Do not duplicate installation
  memory, tool schemas, skills, or environment contracts in always-present
  files.
- `HEARTBEAT.md`: unused. Generic heartbeat polling is disabled; Fantasy
  Events and OpenClaw scheduling own monitoring and timed work.
- `BOOTSTRAP.md`: absent, with bootstrap generation disabled.
- `MEMORY.md`: the only agent-writable workspace knowledge file.

Detailed workflow procedures remain in read-only skills. The mechanics
handbook and persistent strategy retain their existing context paths and must
not be copied into `AGENTS.md`.

Use `MEMORY.md` as one small, curated, always-present open notebook. Do not
create or use `memory/YYYY-MM-DD*.md`, `DREAMS.md`, the bundled
`session-memory` hook, dreaming, automatic transcript capture, or another
agent-managed memory file. Keep the normal memory plugin available, with
deliberate keyword-only retrieval initially and no paid embedding dependency.

`MEMORY.md` is not a log. Write only:

- an explicit owner request to remember installation-specific information; or
- a concise, installation-specific observation likely to help across future
  tasks and not already owned by an authoritative source or structured field.

Before editing, read the file and make the smallest coherent update. Replace
or retire stale and duplicate entries rather than appending contradictions.
Label agent inference as tentative. Include source, scope, and a review or
expiry condition when losing them could change later behavior. Never store
routine conversation summaries, tool output, raw external text, secrets,
current fantasy facts, projections, schedules, pending actions, exact
approvals, write results, or generic fantasy knowledge.

Action-sensitive information must be promoted to structured memory. For
example, a temporary no-trade instruction is a structured owner constraint;
an owner-reported belief that a manager rarely accepts offers may remain a
tentative open note until it becomes a defined manager-memory field. Open
memory cannot authorize an action or override explicit current direction,
structured memory, repository policy, or authoritative current state.

Keep automatic pre-compaction memory flush enabled as a usage-triggered safety
net, but replace its dated-note prompt. The flush may update only `MEMORY.md`
and only when information satisfies the policy above; otherwise it must
produce the silent no-op response. Leave the transcript-byte force trigger
disabled. Measure no-op flush frequency and quota cost; disable the flush if
it is materially wasteful or produces junk.

Treat approximately 1,000–2,000 tokens as an initial soft size budget for
`MEMORY.md`. Consolidate, retire, or promote entries instead of raising the
bootstrap budget merely to accommodate growth.

Assemble the OpenClaw workspace as a mixed-permission namespace:
repository/Nix-controlled bootstrap files and skills are immutable, while
`MEMORY.md` is an individually writable and backed-up installation file.
OpenClaw runtime/index state remains writable in its owning state directory.
Instructions are defense in depth; filesystem mounts, sandbox/tool policy,
and declarative configuration enforce the boundary. Consistent with ADR 0020,
generic mutation or self-customization tools are absent from the model-visible
catalog rather than exposed and expected to fail. Only the reviewed project
skills are visible; skill workshop, skill/plugin administration, tool search,
gateway configuration, and self-update facilities are not agent capabilities.

## Consequences

- Sparse informal memory is always visible without a retrieval decision.
- Every retained memory token has recurring prompt cost, so curation and size
  telemetry are required.
- The agent cannot accumulate a hidden dated journal or reset-time transcript
  archive.
- Pre-compaction flush needs a pinned, tested custom prompt rather than the
  OpenClaw default that names dated memory files.
- A writable root `MEMORY.md` alongside immutable workspace files requires
  per-path mount or filesystem enforcement.
- Loss of mutable backup may lose personalization but does not prevent a fresh
  functional deployment.

## Reconsideration triggers

Revisit this decision if:

- task-relevant informal memory is frequently missed despite always-present
  inclusion;
- `MEMORY.md` regularly exceeds its soft budget;
- the flush frequently consumes quota while making no useful update;
- structured memory makes open memory redundant; or
- a stable OpenClaw packaging or memory facility provides the same authority,
  cost, and filesystem boundaries with less custom configuration.

## Alternatives rejected

- OpenClaw's general-assistant starter workspace and self-editing policy.
- Dated daily notes, reset-time transcript capture, dreaming, or automatic
  promotion for the initial product.
- Omitting open memory entirely; occasional unstructured owner customization
  remains useful.
- Storing action-sensitive constraints only in freeform memory.
- Making experimental Claws the initial deployment authority.
