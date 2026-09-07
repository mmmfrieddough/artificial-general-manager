# ADR 0069: ESPN has no trade-review mode, and the veto tool is not hidden when one is not configured

**Status:** Accepted; retires `OQ-ESPN-07`  
**Date:** September 7, 2026  
**Relates to:** ADR 0020 (minimal model-visible capability surface)

## Context

`FR-READ-012` requires the configured trade-review mode to be established from
authoritative league settings rather than assumed, and `FR-WRITE-015` says that
where the mode is commissioner review or no review, the veto capability is
"absent rather than idle". `OQ-ESPN-07` blocked both halves.

Two things are true and neither was known when those were written.

**ESPN has no trade-review mode.** `docs/research/espn-read-capability-matrix.md`
§4.1 diffed `mSettings`, the wider `allon` view and the settings write echo, and
no mode field appears in any of them. What ESPN stores is `revisionHours` and
`vetoVotesRequired`, two independently writable numbers that accept combinations
its own league-manager form withholds: §4.1 wrote `revisionHours: 0` beside
`vetoVotesRequired: 2` and §4.9 wrote `vetoVotesRequired: 0` beside a 24-hour
window, and both read back unchanged. Commissioner review is not a setting
either: a league manager may push a trade through, veto it, or uphold it
regardless of the vote, under every value of the pair
(`knowledge/espn-mechanics/commissioner-and-platform-controls.md`, `LMGR-C09`).

**Nothing can hide a tool from the agent based on league state.** The
model-visible catalog is a hand-written list of tool names in the workspace
configuration, every adapter registers its tools unconditionally, and the only
runtime gate that exists is the write mode, which leaves a tool visible and
refusing. Absence today is a deploy-time property, not a runtime one.

## Decision

**No trade-review mode is derived, invented, or named.** The two numbers are
read and reported as ESPN reports them. A consumer that needs to know whether a
vote can be cast asks whether both are above zero, at the point where it needs
the answer.

**The veto write, when it is built, is registered like every other tool and
refuses where a vote cannot be cast.** It is not hidden, and no mechanism for
hiding it is built. `FR-WRITE-015`'s absence clause came from a passing
preference for keeping unusable tools out of the catalog, and it is dropped
rather than implemented: it would require inventing conditional registration for
one tool, and the control it buys is small, because a refusal is deterministic
code rather than a judgement the model makes.

Nothing else in `FR-WRITE-015` changes. The conduct policy §4 entries, the
confirmation gate, and the deadline-bound decision point stand as written.

## Consequences

- `OQ-ESPN-07` is retired rather than answered. It asked what establishes the
  review mode; nothing needs one established, so the question has no consumer.
- ADR 0020 still holds for capabilities that are decided once. What is dropped
  is absence that would have to vary with league state, which is a case that
  record never addressed.
- A league whose settings admit no vote gets a tool that refuses. The agent
  learns that at the call rather than from the catalog, which costs one refused
  call and no wrong action.

## Alternatives rejected

- **Derive the three modes `FR-WRITE-015` names and carry them.** It gives a
  name to a setting ESPN does not have, and needs a further value for the pairs
  no mode covers. Every consumer would read it only to ask whether a vote can be
  cast.
- **Build conditional registration so the tool can be hidden.** New machinery,
  for one tool, to buy a control a refusal already provides.
- **Edit the catalog per installation at deploy time.** It works, since one
  installation is bound to one league, and it goes stale silently the first time
  a commissioner changes the setting mid-season.
