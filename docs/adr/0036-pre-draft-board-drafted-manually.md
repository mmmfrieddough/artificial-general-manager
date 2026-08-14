# ADR 0036: Draft support is a pre-draft board the owner drafts from manually

**Status:** Accepted; scheduling, tier sheet, and post-draft record added by
ADR 0037
**Date:** August 2, 2026
**Relates to:** ADR 0011 (projection authority), ADR 0035 (availability factors),
ADR 0023 (conservative client), ADR 0037 (draft-day schedule)
**Evidence:** `docs/research/espn-draft-api.md`, `docs/research/draft-strategy.md`,
`tools/draft-board/`

## Context

Draft support was previously roadmap-only, on the assumption that helping with a
draft meant an agent present in the draft room. Protocol research established
that an independent socket client *can* drive a live draft, which made the
feature possible — and then established several things that make the socket the
wrong place to start.

**The stored pre-draft list is what the owner sees.** A `draftStrategy.draftList`
written over REST becomes the default sort in ESPN's live draft room, renumbered
from 1, with "My Rankings" already selected on load and ESPN's own board one
click away (§5.6). A short list falls through to ESPN's ordering below it.

**ESPN's own board is materially worse than one built from its projections.**
Projections are league-applied to exact per-stat scoring; ranks are a fixed
format-keyed product that ignores league size entirely — 0 of 1026 ranks changed
across a 10→12 team change (§9.2) — and reduce to raw projected points with a
flat ~110-point quarterback discount and no positional baseline at all (§9.3).

**Autopick will not execute a strategy.** It consumes the stored list as a
per-position preference pool, not a ranking: which position gets filled is
ESPN's decision, and only which player at that position is ours (§5.4.2). It
always drafts for need over value once slots fill unevenly, and it has no
best-player-available mode. The live queue *is* consumed in strict order, but it
requires the socket.

**The socket costs a great deal.** One session per team across web and mobile,
so an agent holding the seat signs the owner out of ESPN's own clients; a
persistent transport with sub-second reaction inside a 90-second clock; a
supervision surface that does not exist; and a missed pick latches autopick on
permanently.

## Decision

**Draft support is a board written before the draft. The owner drafts manually.**

- The agent computes a league-aware value board from ESPN's projections, applies
  the ADR 0035 availability conversion, and writes it as `draftStrategy.draftList`
  over REST before the draft-room opens.
- The owner drafts by hand in ESPN's own client, with the board as their view.
- **No socket is held, so no session is taken from the owner**, and no
  supervision surface is required.
- **The board encodes value only.** Roster need comes from the owner looking at
  their own roster; encoding need as well would double-count it.
- **The board is not designed around autopick.** Autopick remains a floor that
  produces a legal roster of players the owner chose, and is not represented as
  executing their strategy.

**Replacement level is VORP** — the best player expected to go undrafted.

Of the conventions available it is the only one that prices the alternative the
owner actually has, which is the waiver wire. The consequence is concrete: it
places kickers and defences around pick 130 with no override, because the best
undrafted kicker is nearly as good as the best drafted one, where VOLS and BEER
both surface a kicker inside the top 45 — actively misleading on a board read
live. It also self-adjusts with depth, converging toward VOLS as leagues deepen,
so one formula travels between leagues.

Draft depth is estimated from ESPN's own rank, which behaves like a consensus or
ADP ordering (§9.3) and is therefore a market observation rather than a forecast,
admissible under `STR-EDGE-04`.

**No league's settings are encoded.** Size, scoring, and lineup slots are read
live; the convention is what this ADR fixes.

## Consequences

- Draft support becomes buildable on the existing REST layer. No persistent
  transport, no new failure model, no session conflict, no supervision surface.
- **The write deadline is `availableDate` by choice, not by measurement.**
  `draftStrategy` tracks the `draftDetail.inProgress` flag, and §5.3 records that
  three separate attempts to express that flag's flip as a function of
  `availableDate` or of draft start were each contradicted — a write seventeen
  minutes *after* the room opened was accepted. The agent still treats room-open
  as the wall: the flag is directly writable, its transition is uncharacterized,
  and being wrong costs the entire board against an hour of projection drift.
  `availableDate` is **read from the league, never computed as `date − 1h`** — for
  `type: AUTOPICK` it equals `date` outright (§3.2), so the offset form would
  silently eliminate the margin on exactly the drafts that have none.
- **The owner keeps every basic decision** — best-player-available versus need,
  when to reach, when to wait. The board contributes valuation, which is what
  ESPN's own board does worst.
- **The board cannot express magnitude.** ESPN's list carries order and nothing
  else, so tier cliffs — the question that actually drives good drafting — are
  invisible in it. A companion tier sheet delivered outside ESPN is required for
  the capability to be worth much. **ADR 0037 accepts it into the initial
  release** and fixes its contents.
- `excludedPlayerIds` is **not** used. It is overridden by the live queue,
  cannot conflict with the stored list (the sets are enforced disjoint), and is
  invisible in the draft room, so it cannot express intent to the owner. A
  do-not-draft judgment is expressed by ranking the player low, which is both
  visible and honoured.
- `positionStrategy` and `roundStrategy` are inert and are neither set nor
  relied upon. A stale `roundStrategy` survives draft resets, so the agent
  clears strategy fields explicitly rather than assuming a reset cleared them.
- Superflex and 2QB leagues need the depth estimate to read the `SUPERFLEX` rank
  type instead of PPR. Not implemented; the capability should refuse rather than
  silently mis-rank.

## Deferred, not rejected: live-draft agency

An agent driving the socket remains on the roadmap. What it buys is now precisely
known: **control over positional allocation**, since the live queue is consumed
in strict order while the stored list is not. That is where the draft-strategy
research locates the measurable edge — roster composition rather than player
choice. It would still require a supervision surface and exclusive ownership of
the league seat, and those costs are unchanged.

## Alternatives rejected

- **Designing the board for autopick.** Tested: with a good board, autopick
  produced a defensible roster and correctly took kicker and defence last. But
  it fills starting slots in an order it chooses, and the rule is undocumented
  and can change without notice. Optimising against it means depending on
  reverse-engineered internals for a path nobody intends to use.
- **VOLS or BEER as the baseline.** Both place a kicker inside the top 45.
- **Consuming ESPN's draft rank directly.** Compliant with ADR 0011 and far
  cheaper, but it ignores league size, matches no scoring configuration exactly,
  and applies no positional baseline — the defects a board is meant to fix.
