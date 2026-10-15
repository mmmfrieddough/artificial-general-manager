# ADR 0062: The Fantasy Data surface is domain-named, scope-bound, and admitted one consumer at a time

**Status:** Accepted; ADR 0096 makes parity one-way and admits the listed-depth and NFL transaction reads

**Date:** September 6, 2026

**Related:** [ADR 0024](0024-three-mcp-shared-source-state.md),
[ADR 0025](0025-zero-cost-football-status-sources.md),
[ADR 0026](0026-official-game-day-inactives.md), and
[ADR 0040](0040-verification-scoped-to-silent-failures.md)

## Context

ADR 0024 gave Fantasy Data MCP its architecture and ADRs 0025 and 0026 gave it
its sources, but neither said what the agent would actually see. The adapter
has been packaged and disabled since M1, and `OQ-DATA-03` held the question of
its tools, bounds, and records open.

Part of that question has since been answered by building rather than by
deciding. The typed availability records, their authority ordering, and the
rule that settles which source governs one game were all built, so the
canonical half of `OQ-DATA-03` no longer needs a decision. What was still
missing was everything on the agent's side of the boundary.

The rest of the question cannot be answered evenly, because the four source
areas are not equally known. One weekly injury report season has been measured
end to end. The game-day inactive publication has never been observed carrying
data by this project, has no archive behind it, and is not known to be
game-scoped or league-wide. The general NFL headline feed's in-season
composition is unknown and the block that would consume it may not survive its
own milestone. The remaining enrichment endpoints are refused outright by the
host serving them under the client string this project pins.

Deciding only what the first source needs would leave three later tools to be
shaped independently, and a naming or scoping rule cannot be tested against one
tool. Deciding all four in full would mean inventing three record contracts
against pages nobody has read.

## Decision

### Tools are named for the domain, not the provider

Fantasy Data MCP tools carry a `football_` prefix, against `espn_` for the
fantasy league platform and `fantasy_` for pure calculation. The three prefixes
name what a tool is about rather than which process serves it.

A provider name is never a tool name. The same availability fact may arrive
from a league publication today and a general NFL feed later, and a tool named
after this week's provider becomes a lie without changing behaviour.

### The surface grows one consumer at a time, and parity is the admission test

A tool is added when a released capability retains a fact the agent would
otherwise be shown without being able to interrogate. A fact rendered into the
ambient reference must have a read behind it; a fact nothing renders and
nothing retains gets no tool. Absence from the catalog stays the primary
control, so a tool arrives with its consumer or not at all.

Four tools follow from the consumers now planned. Only the first is released:

- **The weekly injury report read** is released here. It answers what clubs
  officially reported about named players in one week, and it is the whole of
  what this source promises.
- **The game-day inactive read** is a separate tool rather than a mode of the
  first, because the two carry different authority: an official inactive is a
  definitive hard exclusion for its game, while a game designation is a
  forecast. Its record waits on the first published page.
- **The headline read** is admitted only if the block that renders headlines is
  released. It is the same fixed retrieval that block already makes, taking no
  query of any kind, which is what keeps parity from reintroducing the
  open-ended news endpoint this project excludes.
- **The enrichment read** is admitted per field, each with a named consumer,
  rather than as one tool covering everything the endpoints return.

### Every read is bounded by a scope the caller must supply

A read takes the subjects it is about and has no unscoped form. The weekly
report runs to roughly three hundred rows a week and two rows in three are at
positions no fantasy lineup starts, so a read with nothing to narrow it is the
whole-page retrieval the design excludes, arriving as a tool result instead of
as a URL.

The season is never a parameter. It comes from the installation, which is what
forecloses the provider's archive: the pages reach back decades and nothing the
agent can say addresses a season this installation is not playing. The week is
free within that season, because the report is addressed by week and reading a
week already played is bounded rather than historical.

### Freshness is the server's judgement, and a refresh arrives with its occasion

The caller does not state how old an answer it will accept. Each read carries
the age its own source justifies, and returns how old the answer was, matching
how the ESPN adapter already treats it.

`FR-DATA-005` permits an explicit refresh operation and does not require one,
and none is added here. The sources revalidate against nothing, so a refresh
transfers the whole document, and the reference is rebuilt before every outer
turn already. The occasion that genuinely needs state newer than the cache is
the pregame inactive window, so the refresh is decided with the inactive read
rather than in advance of it.

### The source's own terms bound retrieval and retention

Releasing a source inherits the conditions its access review was accepted
under, and two of them constrain code rather than judgement.

Retrieval stays inside the schedule the monitoring decision sets, so a read
the agent can call at will carries a default reuse window wide enough to hold
repeated asking within that bound. A caller with a schedule of its own passes
its own.

Retention stays at one current snapshot. These documents are therefore held in
the shared cache, which keeps one per request, and not in the observation
record beside it, which keeps a row for every document a source changed its
mind about.

### What the surface must never acquire

No tool takes a URL, a path, a query string, a provider request, or a search
term. No tool returns article prose. No tool exposes a field whose existence
would imply a claim these sources cannot support: a daily practice
progression, a complete transaction ledger, a reserve-list return date, an
independent depth authority, or a guaranteed return window.

Nothing in a result is guessed. A subject matching more than one source record
is reported as ambiguous rather than resolved, and a source record matching no
canonical player stays an attributed source record.

### A page that published nothing is unknown, never empty

An unpublished page renders its full scaffold at a size inside the range a
populated page occupies, so no status, size, or completeness test on the
scaffold separates the two. Every read reports whether the source published at
all, as a field the agent must read before the rows, and absence of a subject
from an unpublished page is never a fact about that subject.

### The agent's records are not the canonical ones

What a tool returns is shaped for the agent and is a distinct layer from the
canonical record behind it, as the ESPN adapter already treats it. Canonical
records keep the joins, provider keys, and authority the reconciliation rules
need; results carry what a decision turns on, in the source's own vocabulary.

## Consequences

- Fantasy Data MCP is enabled with one tool, and the surface has a rule for
  admitting the next rather than a precedent to copy.
- Three tools are named and bounded without their records being invented. Each
  is blocked on a specific question, and each question resolves by observation
  rather than by further deciding.
- The prohibitions are stated in one place, so a proposed tool is checked
  against them rather than against a reading of several requirements.
- Requiring a scope makes some questions several calls that one unbounded call
  would have answered. That is the intended cost.
- A later change that shortens the reuse window or writes these documents to
  the observation record breaks a condition rather than tuning a value.
- Reference parity is now a property two components must jointly hold, and
  nothing announces its loss: a fact rendered with no read behind it looks
  exactly like a fact with one until the agent asks. It is checkable once both
  sides carry content, which is the point at which it becomes worth checking.

## Alternatives rejected

- **Name tools after the provider.** `nfl_` reads as the initial provider
  rather than the domain, and misnames the same fact when it arrives from
  somewhere else.
- **Decide only the first tool.** A naming and scoping rule cannot be tested
  against one tool, and three later tools would each be shaped alone.
- **Specify all four record contracts now.** Three would be written against
  pages this project has never seen carrying data.
- **Let the caller state the freshness it accepts.** It puts a provider's
  request economics into a model's judgement, on sources that offer no cheap
  revalidation.
- **Expose one refresh operation covering every source.** Its only justified
  occasion belongs to a source that is not built.
- **Allow an unscoped read of the whole published page.** It is the retrieval
  the design excludes, reached by a different route.
