# Proposal: draft support

**Status:** Approved and applied August 2, 2026
**Date:** August 2, 2026
**Applied to:** ADR 0035, ADR 0036, `docs/adr/README.md`,
`docs/product-spec.md`, `docs/architecture.md`, `docs/open-questions.md`,
`docs/roadmap.md`
**Evidence:** `docs/research/espn-draft-api.md`,
`docs/research/draft-strategy.md`, `tools/nfl-availability/`,
`tools/draft-board/`, `tools/espn-draft-harness/`

## Outcome

Draft support **enters the initial release**, but not as the feature originally
scoped. It is a **pre-draft board written over REST that the owner drafts from
manually** — no socket, no held session, no supervision surface. An agent
present in the draft room remains roadmap-only.

The reasoning is in ADR 0036. The short version is that three findings inverted
the shape of the problem:

- A `draftStrategy.draftList` written over REST becomes the **default sort in
  ESPN's live draft room**, renumbered from 1, with ESPN's own board one click
  away. That makes a no-socket draft capability viable at all.
- **Autopick will not execute a strategy.** It consumes the stored list as a
  per-position preference pool, choosing which position to fill itself, so it
  always drafts for need over value and has no best-player-available mode. The
  live queue *is* consumed in strict order — but that needs the socket.
- ESPN's own draft rank is **materially worse than a board built from its
  projections**: format-keyed, size-blind, and reducible to raw projected points
  with a flat quarterback discount and no positional baseline.

## Where each piece landed

| Item | Applied to |
|---|---|
| Draft capability shape, VORP baseline, exclusions and strategy fields unused | **ADR 0036** (new) |
| Availability factor derived by measurement rather than inherited | **ADR 0035** (new, amends ADR 0033 boundary condition 1) |
| Rejected-vs-unacknowledged writes, delayed verification, failure bodies that are not state | `product-spec.md` `FR-WRITE-013` (new) |
| Draft results are a post-completion record; `-1` sentinel; negative D/ST ids | `product-spec.md` `FR-READ-007` |
| Non-goal clarified so ADR 0036 does not read as contradicting it | `product-spec.md` non-goals |
| Verification sequence corrected for reverting writes and misleading failure bodies | `architecture.md` §7.1 |
| Draft-reset endpoint excluded from the capability surface | `architecture.md` §7.1, credential blast radius |
| In-season tier double-counting, supervision surface | `open-questions.md` `OQ-DRAFT-B/C` |
| Non-commissioner board write | `open-questions.md` `AS-ESPN-04` (assumption, blocks nothing) |
| Live-draft support and the tier sheet, with costs stated | `roadmap.md` |

## Corrections this proposal's earlier draft contained

Recorded because each was believed, written down, and acted on before being
disproved — the pattern matters more than the individual errors.

- **"REST omits D/ST picks."** It does not. D/ST carry negative player ids and
  our own analysis code filtered `playerId > 0`. Four "independent
  confirmations" were four runs of one broken filter; identical results across
  runs are evidence of a deterministic pipeline, not of a real effect. The
  simulator had the phantom behaviour implemented in it. An earlier version of
  this proposal asked to qualify `FR-READ-007` on these grounds; that request is
  withdrawn.
- **"Two auto-reconnecting clients livelock over the seat."** Observed, but the
  other client was our own orphaned process, not ESPN's. The mechanism is real
  and the fixed-backoff bug behind it was fixed; the claim about ESPN's client
  fighting for the seat was retracted.
- **"`excludedPlayerIds` is the right place for hard vetoes."** It is overridden
  by the live queue, cannot conflict with the stored list, and is invisible in
  the draft room.
- **"ESPN under-ranks tight ends; take one earlier."** True for a 10-team VOLS
  board against ESPN's STANDARD rank; false for a shallow full-PPR league, where
  TE scarcity largely evaporates.
- **"No positional difference in availability."** Asserted from five seasons at
  n≈48. Eleven seasons show ESPN's RB/WR split is broadly right. The honest
  statement was always "not detectable at this sample size."

## Not decided here

- **The season-long API** — lineups, waivers, trades, live scoring — remains
  entirely unexplored, and is seventeen weeks of recurring behaviour against one
  day of draft. It is where the product's real risk sits.
- **Auction and keeper formats.** Unexamined.

*Subsequently decided:* the tier sheet, draft-day scheduling, and the post-draft
record were settled by ADR 0037.
