# ADR 0027: Two-layer agent-editable memory split by directive versus observation

**Status:** Accepted; amended by ADR 0034 and ADR 0100  
**Date:** July 30, 2026  
**Amends:** ADR 0014 and ADR 0019

## Context

ADR 0014 declared that installation memory would have two forms: structured
owner/league memory with predefined categories, and one small open
agent-managed file. ADR 0019 defined the open file. Structured memory was left
to `OQ-STATE-01` and deferred out of the first slice.

That left the open-memory policy incoherent. Its central discipline—promote
action-sensitive information to structured memory—pointed at a layer with no
schema, no write path, and no released existence. No agent-facing MCP domain
could host a memory write tool: Fantasy Tools MCP is defined as pure and
stateless.

The desired capability is a small set of owner- and league-specific facts the
agent can capture conversationally and reuse: player or team priorities, league
conventions, and observations about other managers. Hard deterministic
enforcement of any of these is explicitly not wanted.

Research into schema-shaped agent memory found the pattern well established
elsewhere—Letta memory blocks, Mastra schema-based working memory—but absent
from OpenClaw, which offers no schema, template, or field-constraint facility.
Building typed fields would require a custom tool and a new service boundary.

OpenClaw does provide `USER.md`, a built-in directive layer that ADR 0019
marked unused. It carries imperative directives with observed-date and
active/superseded metadata, loads at session start under its own smaller
bootstrap budget, is agent-editable conversationally, and documents
supersede-in-place semantics and explicit anti-accumulation guidance.

## Decision

Adopt `USER.md` as the second memory layer. Structured memory is the built-in
user model, not a schema engine. Do not build typed fields, a field registry, a
memory write tool, or a fourth MCP domain.

The two layers divide by grammatical mood and authority:

- **`USER.md` is imperative.** Entries are directives beginning with an
  imperative verb, one instruction each, carrying `observed:` date and
  `active`/`superseded` status. A directive is complied with. It holds owner
  preferences, player and team priorities, and league conventions that ESPN
  does not model.
- **`MEMORY.md` is declarative.** Entries are observations and durable facts.
  An observation is weighed against current evidence, not obeyed. It holds
  manager tendencies, tentative inference, and low-stakes recollection.

The upstream "behavioral versus non-behavioral" framing is rejected as
imprecise; every included token affects behavior. Compliance versus weighing is
the operative distinction, and it aligns with the existing authority ordering.

Retain the entry format as the schema. Imperative mood constrains granularity,
`observed:`/`status:` constrain lifecycle, and supersede-in-place constrains
updates. Do not pre-seed fixed headings in either file: empty scaffolding
consumes a constrained budget permanently, presupposes an unvalidated taxonomy,
and does not prevent the structural drift that only a typed tool could prevent.
Guidance about what qualifies and at what granularity belongs in the memory
policy prose, which costs nothing in the injected files.

Apply this classification test before storing anything:

> If a deterministic component reads it, it is installation configuration or
> state, not memory. Memory is what the model reads.

House rules therefore split. Settings ESPN enforces—trade deadline, roster
limits, waiver type, scoring, FAAB budget—arrive as authoritative league state
and must never be restated in memory, which would create a stale duplicate of a
canonical fact. Only conventions ESPN does not model are memory, and their
useful form is normally a directive.

Routing is the agent's responsibility, not the owner's. The owner states
information conversationally and the agent selects the layer by mood. When an
item could be either, the agent must state where it stored the item or ask.
When ambiguity remains, **default to `MEMORY.md` and ask**: an observation
misfiled as a directive is obeyed without scrutiny, while a directive misfiled
as an observation is merely weighed. The failure modes are asymmetric and the
safer default follows the authority ordering.

Record provenance. Owner-stated and agent-inferred entries must be
distinguishable, because the agent may freely revise its own inference but must
not silently overwrite something the owner stated directly. The `observed:`
field records when, not from whom.

Treat both budgets as measured rather than chosen. Set them from observed seed
output once the owner-interview flow exists, not from an advance estimate. The
governing concern is attention hygiene rather than token cost: an always-present
file competes for attention on every task, including those where none of its
content is relevant.

Pin `agents.defaults.bootstrapMaxChars` and
`agents.defaults.bootstrapTotalMaxChars` explicitly. Bootstrap files that
exceed their budget are truncated silently in the injected copy while the
on-disk file remains intact, which is an unacceptable failure mode for
directives and memory. Stay comfortably below both caps and assert injected
size equals raw size rather than relying on the caps as backstops.

## Consequences

- Structured memory costs approximately nothing and no longer needs deferral
  from the first slice.
- The promotion path in ADR 0019 resolves to a concrete destination.
- Two agent-editable files exist instead of one; both are backup material and
  both consume bootstrap budget on every run.
- Neither file is protected against agent restructuring. Damage is recoverable
  through backup and correction rather than prevented.
- The total bootstrap cap becomes a shared constraint between memory and the
  mechanics handbook, so handbook sizing decisions now affect memory headroom.
- Manager observations are the category most likely to outgrow the budget and
  are the expected trigger for reconsidering per-entity structure.

## Reconsideration triggers

Revisit this decision if:

- either file stops being scannable at a glance, particularly from accumulated
  manager notes;
- the agent routinely misroutes entries between the two layers despite policy;
- agent restructuring of either file causes real loss rather than recoverable
  noise;
- a value genuinely requires deterministic consumption, which would move it to
  configuration rather than expand memory; or
- a pinned OpenClaw release adds a supported schema or field-constraint
  facility.

## Alternatives rejected

- A typed schema engine with a custom memory write tool. No existing service
  boundary could host it, and the actual content is almost entirely
  non-numeric.
- The MCP knowledge-graph memory server. Wrong shape, a fourth MCP against
  ADR 0024, and a general mutation surface against ADR 0020.
- Merging both layers into `MEMORY.md`. This would collapse a distinction the
  runtime already maintains with separate budgets and would place
  behavior-changing directives in the same low-authority bucket as tentative
  observations.
- Pre-seeded fixed headings. Permanent budget cost, unvalidated taxonomy, and
  no enforcement benefit.
- Protected players, targets, and avoidances in any form, enforced or
  advisory. Such a constraint restricts the search space at unbounded and
  unobservable cost: the move it blocks is never surfaced, so the owner cannot
  review what it cost. Removed from the product rather than deferred, which
  amends ADR 0014's enumeration of installation-memory contents.
- A player, team, or personnel preference feature. Preference was considered
  and declined: it can only reduce expected competitive performance, its cost
  cannot be verified without a counterfactual season, and correlated small
  biases accumulate rather than staying bounded. Affinities are therefore an
  excluded memory category rather than a supported one, and no prompt
  describes how to apply one—instructions for handling a category of input
  tend to induce the model to seek that input.
