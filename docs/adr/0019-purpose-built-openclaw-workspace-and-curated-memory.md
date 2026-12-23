# ADR 0019: Use a purpose-built immutable OpenClaw workspace with one curated open-memory file

**Status:** Accepted; memory layering amended by ADR 0027; the heartbeat and
`HEARTBEAT.md` amended by ADR 0047, which makes both the declared tick rather
than facilities to disable; write path, workspace enforcement, and memory flush
amended by ADR 0049; unattended-plan authority added by ADR 0034; the heartbeat
turned off again by ADR 0080; memory plugin removed by ADR 0146  
**Date:** July 27, 2026  
**Amended:** August 24, 2026. Scoped the prompt guarantee to the content this
project authors. The decision is unchanged.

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
- `USER.md`: adopted by ADR 0027 as the directive memory layer. `TOOLS.md`:
  unused initially. Do not duplicate tool schemas, skills, or environment
  contracts in always-present files.
- `HEARTBEAT.md`: unused. Generic heartbeat polling is disabled; Fantasy
  Events and OpenClaw scheduling own monitoring and timed work.
- `BOOTSTRAP.md`: absent, with bootstrap generation disabled.
- `MEMORY.md`: the observational memory layer. With `USER.md` it forms the
  complete set of agent-writable workspace knowledge files.

Detailed workflow procedures remain in read-only skills. The mechanics
handbook and persistent strategy retain their existing context paths and must
not be copied into `AGENTS.md`.

Use `MEMORY.md` as one small, curated, always-present open notebook. Keep the
normal memory plugin available, with deliberate keyword-only retrieval
initially and no paid embedding dependency; `memory.search.provider` defaults
to `"openai"`, so keyword-only operation must be configured explicitly.

Dated `memory/YYYY-MM-DD*.md` notes, `DREAMS.md`, dreaming, the bundled
`session-memory` hook, and automatic transcript capture are absent. This is a
**deployment configuration directive, not prompt content**. Prefer a supported
setting where the pinned release provides one; otherwise enforce it through
filesystem lockdown. Dreaming defaults to enabled and must be positively
disabled rather than left alone.

Consistent with ADR 0020, the prompt content this project authors must not
enumerate absent memory facilities. Naming them would introduce the model to
capabilities it would otherwise never consider. It names the destination, never
the prohibition: memory means `MEMORY.md` and `USER.md`, full stop. The custom
flush prompt likewise directs writes positively rather than listing exclusions.
This trades an instruction layer of defense for a smaller model-visible
capability surface, which makes the configuration and filesystem boundary
solely responsible for the outcome and raises the weight of the corresponding
absence tests.

`MEMORY.md` is not a log. Write only:

- an explicit owner request to remember installation-specific information; or
- a concise, installation-specific observation likely to help across future
  tasks and not already owned by an authoritative source or by a `USER.md`
  directive.

Before editing, read the file and make the smallest coherent update. Replace
or retire stale and duplicate entries rather than appending contradictions.
Label agent inference as tentative. Include source, scope, and a review or
expiry condition when losing them could change later behavior. Never store
routine conversation summaries, tool output, raw external text, secrets,
current fantasy facts, projections, schedules, pending actions, exact
approvals, write results, or generic fantasy knowledge.

Action-sensitive information must be promoted to the directive layer defined by
ADR 0027. For example, a temporary no-trade instruction is a `USER.md`
directive; an owner-reported belief that a manager rarely accepts offers
remains a tentative `MEMORY.md` observation. Open memory cannot authorize an
action or override explicit current direction, directive memory, repository
policy, or authoritative current state.

Keep automatic pre-compaction memory flush enabled as a usage-triggered safety
net, but replace its dated-note prompt. ADR 0049 has since disabled it: the
pinned release admits neither half of that instruction. The flush may update only `MEMORY.md`
and only when information satisfies the policy above; otherwise it must
produce the silent no-op response. Leave the transcript-byte force trigger
disabled. Measure no-op flush frequency and quota cost; disable the flush if
it is materially wasteful or produces junk.

Treat approximately 1,000–2,000 tokens as a provisional soft size budget for
`MEMORY.md`, superseded by measurement under ADR 0027. Consolidate, retire, or
promote entries instead of raising the bootstrap budget merely to accommodate
growth.

The governing concern is attention hygiene rather than recurring token cost. At
this scale the cost against the active window is minor; the real risk is that
an always-present file competes for attention on every task, including those
where none of its content is relevant. Bootstrap budgets are separately
enforced by silent truncation of the injected copy, so the caps must not be
treated as backstops. See `docs/research/agent-memory-structures.md`.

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
- Every retained memory token consumes attention on every task, so curation and
  size telemetry are required.
- No instruction backstop exists if the filesystem or configuration boundary
  has a gap. The prompt content this project authors carries no prohibition
  (`FR-COMPACT-009`).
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
- the `USER.md` directive layer makes open memory redundant; or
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
