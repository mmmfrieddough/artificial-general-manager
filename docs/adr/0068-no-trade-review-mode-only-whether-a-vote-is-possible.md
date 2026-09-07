# ADR 0068: There is no trade-review mode, and what is derived is whether a veto vote can be cast

**Status:** Accepted; resolves `OQ-ESPN-07`  
**Date:** September 7, 2026  
**Relates to:** ADR 0004 (semantic ESPN integration hiding wire detail), ADR 0011 (missing stays missing and unknown stays unknown)

## Context

`FR-READ-012` requires the configured trade-review mode to be established from
authoritative league settings rather than assumed, because that mode decides
whether the `FR-WRITE-015` vote capability and the `docs/conduct-policy.md` §4
veto entries exist at all. `FR-WRITE-015` names three modes: a league vote,
commissioner review, and no review.

ESPN has no such setting. `docs/research/espn-read-capability-matrix.md` §4.1
diffed `mSettings`, the wider `allon` view and the settings write echo, and
`settings.tradeSettings` carries `allowOutOfUniverse`, `deadlineDate`, `max`,
`revisionHours`, `vetoVotesRequired` and `acquisitionBudgetTradingDisabled`.
There is no mode field in any of the three, so picking a different view does not
produce one.

Nor is the mode hiding in the pair. The two numbers are independently writable:
each was written alone and read back unchanged, including `revisionHours: 0`
alongside `vetoVotesRequired: 2`, and §4.9 wrote `vetoVotesRequired: 0` against
the restored 24-hour window and read that back too. Both are combinations ESPN's
own league-manager form withholds, so the pair ranges over states no mode
describes.

Commissioner review is not a setting at all. A league manager may push a trade
through, veto it, or uphold it regardless of the vote, and that authority is
standing rather than selected: it is present under every value of the two
fields, alongside a league vote rather than instead of one
(`knowledge/espn-mechanics/commissioner-and-platform-controls.md`, `LMGR-C09`).

So `FR-READ-012` asks for a value that does not exist, and the first question is
not how to reconstruct it but what the requirement needed it for.

## Decision

### No mode is derived, invented, or named

`FR-WRITE-015`'s three modes describe a product ESPN does not have. Introducing
them here as a derived vocabulary would put a token in the agent's context that
reads like a setting ESPN reports, and a third value would then have to be
invented for the pairs no mode covers.

### What is derived is whether a veto vote can be cast, in three states

Every consumer the mode was wanted for asks one question: may the owner vote
against a trade between other teams? That is what `FR-WRITE-015` releases on,
what the §4 veto entries take as their precondition, and what the ambient
reference has to be honest about. It is derived once, beside the two numbers,
which stay on the record unchanged:

- **True**, where the window and the threshold are both above zero. There is an
  interval in which to vote and a count of votes that overturns a trade. This is
  the configuration §7.6 exercised end to end: a vote from a team party to
  nothing landed in `teamActions`, a second vote met the threshold, and the
  trade was cancelled.
- **False**, where the window is zero, whatever the threshold says. A pending
  trade carries `processDate = acceptedDate + revisionHours` before anything has
  processed (§7.6), so a zero window processes the trade at the moment it is
  accepted and leaves no interval to vote in. This is also where ESPN's menu
  option "No Trade Review" has to land: the wire field is an hours count,
  reading `24` on the observed league and on all six league templates, so the
  menu's day options are `24`, `48` and `72` and no review has nowhere else to
  go.
- **Nothing**, where the window is above zero and the threshold is zero. ESPN
  stores that pair and no trade has been seen under one, so whether a vote
  carries there is a guess: it could mean voting is switched off, or that any
  single vote suffices. §4.9 reads it the first way in passing, which is the
  inference `OQ-ESPN-07` says belongs in a decision rather than in a research
  record. The window still holds the trade either way, which is why this is not
  folded into false.

### Nothing is not a weaker true

Only true releases anything. Both of the other states withhold the vote
capability and take the §4 veto entries out of context, so the derivation can
enable on a positively established pair alone. That asymmetry is the point of
deriving at all: the expensive failure is casting a public, irreversible vote
against a named manager in a league whose settings did not admit one, and the
cheap failure is declining to vote in a league that would have allowed it.

## Consequences

- The derivation lives with the league read, so the answer arrives wherever the
  settings do: the semantic read, the settings tool the agent calls, and the
  ambient reference block it reads every turn.
- The two integers stay on the record beside it and keep their own meanings. The
  window is the deadline a review workflow derives its decision point from, and
  the threshold is what a tally is measured against, so neither is replaced by
  the derived answer.
- `FR-WRITE-015`'s release condition survives its vocabulary. Read as "released
  only where a league vote is configured" it names a setting that does not
  exist; read as "released only where a vote can be cast" it is exactly this
  value, and commissioner review drops out of the requirement rather than
  needing a home.
- A league that changes either setting mid-season moves on the next read, and
  any trade already accepted stays under the settings in force when it was
  accepted (`TRAD-C14`). Nothing here reconstructs that: a trade under review is
  read from its own record rather than from the current settings.
- The unsettled state reaches the agent as unsettled rather than as an absence,
  so a league in it gets a reason for the silence instead of a veto subject that
  never comes up.

## Reconsideration triggers

Revisit when:

- ESPN adds a field that states review behaviour directly, which would make the
  whole derivation unnecessary;
- a trade is observed under `revisionHours: 0` and does not process at
  acceptance, which would break the reasoning behind false;
- a trade is observed under a positive window with `vetoVotesRequired: 0`, which
  would settle the third state into one of the other two;
- the league-manager form is seen offering a review period this mapping does not
  cover, such as a value below a day.

## Alternatives rejected

- **Derive `FR-WRITE-015`'s three modes and carry them as a token.** It gives a
  name to a setting ESPN does not have, needs a fourth value for the pairs no
  mode covers, and puts "commissioner review" into the agent's vocabulary as
  something a league could be in. Every consumer would then read the mode only
  to ask the one question above.
- **Decide from the threshold alone.** A threshold above zero with no window to
  cast a vote in reads as a vote and releases the capability into a league where
  none is possible, which is the expensive direction.
- **Fold the unsettled pair into false.** It withholds the capability correctly
  and states something unobserved as fact. The trade still waits out the window
  under that pair, so a reader told the league processes at acceptance is told
  something wrong about the timing.
- **Let each consumer read the two integers.** The rule would be restated at the
  renderer, the settings tool, the write gate and the conduct branch, which is
  the drift `FR-READ-012` exists to prevent by requiring the answer to be
  established rather than assumed.
- **Ask the owner during setup.** They would read it off the league-manager page
  holding the two fields this already reads, it adds a question to a workflow
  that is not a precondition for correct operation, and the answer goes stale
  silently when the setting changes.
