# ADR 0037: Draft-day schedule and post-draft record

**Status:** Accepted; ADR 0082 moves the re-timing of the draft's jobs to the
reconciliation wake; ADR 0100 ranks rosters week by week and refuses the board
once a game has kicked off since the draft
**Date:** August 2, 2026
**Relates to:** ADR 0036 (pre-draft board), ADR 0016 (runtime-derived phase-aware
scheduling), ADR 0029 (declared reconciliation tick), ADR 0035 (availability
factors), ADR 0011 (projection authority)
**Evidence:** `docs/research/espn-draft-api.md`, `tools/draft-board/`

## Context

ADR 0036 fixes *what the board is*. It does not say when the board is written,
what else the owner receives, or what happens once the draft ends. Three
measured behaviours constrain all three answers.

**The write deadline is uncharacterized.** `draftStrategy` tracks the
`draftDetail.inProgress` flag, which is a stored, directly writable field rather
than a derived one, and §5.3 records that three separate attempts to express its
transition as a function of `availableDate` or of draft start were each
contradicted — a write seventeen minutes *after* the room opened was accepted.
There is no measured moment to schedule against.

**The schedule is mutable, and it can be destroyed rather than changed.**
`draftSettings.date` stays writable until `availableDate` (§5.3), and ESPN
**resets the schedule if the league is not full sixty minutes before the draft**
— removing `date` and `availableDate` entirely rather than restoring any
previous value (§3.3). A one-shot scheduled from a date read once may fire
against a draft that has moved, or against no draft at all.

**Draft results are a post-completion record**, not a live feed (`FR-READ-007`),
and every pick carries `teamId`. Every team's roster therefore becomes readable
in a single call the moment the draft ends, and by no means before it.

## Decision

### The schedule

Five derived one-shots, reconciled by the ADR 0029 tick during the preseason
phase. **Each run re-reads `draftSettings` and re-derives its own successors.**
No job trusts a date established by an earlier run.

| Anchor | Purpose |
|---|---|
| reconciliation tick, preseason phase | derive and retire the one-shots below from live `draftSettings.date` |
| `date − 7d` | rehearsal — build and **write** the board |
| `date − 24h` | primary board write |
| `availableDate − 30m` | final board write; deliver the tier sheet |
| draft completion | read the record; produce the post-draft artifacts |

**The rehearsal writes for real.** It is not a dry run. `AS-ESPN-04` — that a
non-commissioner may write `draftStrategy` — is classified as blocking nothing
on the reasoning that a role-gated write would fail *at setup, long before a
draft*. Nothing makes that true unless something attempts the write early. The
same run is where an unsupported league is refused rather than silently
mis-ranked (ADR 0036: superflex and 2QB need the `SUPERFLEX` rank type), and
where an unpopulated preseason projection set surfaces with a week of margin.

**T−24h is the primary write, not a fallback.** ESPN's fullness rule bounds how
late a schedule can be *set* only in leagues that are not full; a full league
can be rescheduled with less warning than the tick provides. A board already
written survives that. A board still pending does not. The early write also
supplies the only human review window that exists.

**The final write is a refresh, and `availableDate` is the wall.** Every board
write is guarded by a fresh `inProgress` read immediately beforehand, so an
uncharacterized boundary is *detected* rather than assumed. Thirty minutes of
margin before the wall exists because `FR-WRITE-013` verification is delayed and
a failed write needs somewhere to retry.

**`availableDate` is read from the league, never computed as `date − 1h`.** For
`type: AUTOPICK` it equals `date` outright (§3.2), so the offset form would
invent margin on exactly the drafts that have none.

### What the owner receives

**The tier sheet enters the initial release**, moving out of roadmap-only. A
schedule that delivers nothing at T−90m has no reason to run, and ADR 0036 names
the tier sheet as required for the board to be worth much: ESPN's list carries
order and nothing else, so a sixty-point cliff and a half-point gap render
identically.

It carries what the ordered list cannot:

- **tier boundaries** in the value curve;
- **the owner's own pick numbers**, derived from draft order and snake position;
- **which tiers cannot survive to the next pick** — the join of the two above,
  and the reason the sheet is worthless without the owner's seat;
- **the largest board-versus-ESPN-rank disagreements**, because those are
  precisely the picks where the room will apply pressure, and the only thing
  that helps is having the reasoning already in hand.

Those four fields are **derived from `STR-WF-DRAFT`**, not chosen independently
of it: that policy makes a tier break the only stated source of draft urgency and
assigns slot coverage to the owner, which is what the second and third items
serve.

**A tier breaks where a gap exceeds `k` times the median gap in a ±`W`
neighbourhood, within position** — `k=4.0`, `W=10`. This resolves what
`OQ-DRAFT-D` asked, and the neighbourhood is the reason it resolves. Measured on
the committed fixture: normalizing against the whole position puts eight breaks
in the top twelve, because a positional tail is nearly flat and drags the median
toward zero. Against a rolling window, `k` of 3.0, 4.0, and 6.0 give five, five,
and four breaks in the top sixteen — **the threshold is not the sensitive
parameter**, which is what makes a chosen constant defensible here where a fitted
cluster count would not be.

Gaussian-mixture clustering was the located alternative and is rejected: its
component count is exactly the unjustified free parameter, and when a break looks
wrong there is no local quantity to inspect. Each break prints its own gap in
points for the same reason — a poor cut stays visible rather than authoritative.

**No generic draft strategy is generated.** Advice that does not depend on this
league, this board, and this seat is fixed truth, and rendering it through a
model makes it vary between runs while the truth does not. It belongs in a
document read once. Everything the agent emits about the draft must be derived
from state.

### The post-draft record

Read once at completion, honouring `FR-READ-007` — `playerId: -1` is an unfilled
slot and D/ST carry negative ids.

1. **Roster reconciliation.** Required regardless of the rest: the drafted roster
   is the season-long product's initial state.
2. **Baseline calibration.** VORP assumes the top `teams × rounds` players by
   ESPN rank are drafted and prices replacement from the remainder (ADR 0036).
   Comparing that predicted-undrafted set against the actual one measures the
   baseline directly, within minutes of the draft ending. It is the only
   assumption in the pipeline falsifiable on the same day, and the direct test of
   whether ESPN's rank is the ADP proxy the board takes it for.
3. **Deviation log.** Where the owner drafted off-board, recorded without
   judgment as a preseason input for the following year.
4. **League-wide roster ranking.**

**Roster strength is scored as an optimal starting lineup in projected points,
not as a sum of board value.** VORP prices a *pick*; a roster is not the sum of
its picks, because only starters score. A summed-VORP ranking gives full credit
to a third elite runner filling two slots, and so systematically overrates
position hoarding — which is the roster shape a value-only board with no need
term encourages, and therefore the shape the owner is most likely to have. The
bias would flatter our own drafting philosophy structurally, not merely
numerically. Lineup slots are read live; bench is counted at a discount;
the ADR 0035 availability factor still applies, because expected output is the
quantity of interest.

**Replacement level is omitted here.** It is a per-position constant that
cancels when whole teams are compared, and carrying it in double-penalizes. VORP
is the draft-decision currency; projected points are the team-strength currency.

**It is computed twice and both are reported** — once on the adjusted board and
once on ESPN's raw projections with no adjustment at all. Where the two disagree,
**the disagreement is the output.** This converts the residual self-bias from a
disclaimer into a measurement, on data already in hand.

**Standings are reported as point gaps, not as ranks alone.** Teams separated by
less than projection error are tied, and an ordinal hides that.

**No grade is issued.** A grade computed from the projections the board was built
from scores its own homework: it would rate the owner well whenever the owner
followed the board, measuring compliance rather than quality. The honest
season-level answer — realised points against board value — is not available
until the season ends.

## Consequences

- Draft-day work becomes ADR 0016 baseline purposes with runtime-derived timing.
  No new scheduling mechanism, and the ADR 0029 tick already owns creation,
  retirement, and overdue invocation. The three preparation anchors are modes of
  one workflow, `STR-SKILL-DRAFT-PREP`; completion routes to
  `STR-SKILL-DRAFT-RECAP`.
- **The board is written up to three times.** Writes are idempotent and the
  endpoint is team-scoped, so repetition is cheap; the cost is three sets of
  projections read instead of one.
- **A destroyed schedule is reported by whichever job meets it**, as a branch of
  step 1 rather than by a job that exists to look for it.
- The tier sheet is a **delivery surface outside ESPN**, so it inherits ADR 0032
  turn discipline and is an explicit notification rather than incidental output.
- The roster ranking needs every team's lineup solved, not just the owner's. That
  is a bounded optimisation over ten to twelve rosters and reuses the projection
  read the board already performs.
- **`OQ-DRAFT-B` still gates the in-season reruns.** The weekly roster ranking is
  attractive and mostly free once the season-long product holds the state, but it
  consumes the same availability factors whose in-season double-counting is
  unresolved.

## Alternatives rejected

- **A single write at T−90m.** Puts the entire capability on one execution
  against a hard wall, with no margin for a role failure, an unsupported league
  setting, an empty projection set, or a reschedule inside the tick interval.
  Every one of those becomes unrecoverable at exactly the moment nothing can be
  done about it.
- **Scheduling from a date read once.** Contradicted by both the commissioner's
  ability to move the draft and ESPN's ability to delete the schedule outright.
- **A dedicated fullness checkpoint just after `date − 60m`.** ESPN deletes the
  schedule at that moment when a league is not full, and an earlier draft of this
  ADR gave that its own anchor. In a full league the job reports nothing every
  time it ever runs, and in a league that is *not* full the owner already knows —
  an empty seat in August is the most visible fact about a league, and there is
  no action the report would prompt. The measured behaviour is retained where it
  costs nothing: any derived job that meets a deleted schedule reports it
  (`FR-SCHED-016`). A check that cannot fail usefully is not a check.
- **Grading the draft.** Circular against its own inputs, and a number invites
  belief in proportion to its precision.
- **Summing board value across the roster.** Simpler, and wrong in the specific
  direction that would make the agent's own recommendations look good.
- **Generating draft strategy advice.** Variable output for fixed truth, spending
  trust the computed artifacts need.
