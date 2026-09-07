# ADR 0068: The trade review mode is derived from the window and the threshold, and only a positive pair is a league vote

**Status:** Accepted; resolves `OQ-ESPN-07`  
**Date:** September 7, 2026  
**Relates to:** ADR 0004 (semantic ESPN integration hiding wire detail), ADR 0011 (missing stays missing and unknown stays unknown)

## Context

`FR-READ-012` requires the configured trade-review mode to be established from
authoritative league settings rather than assumed, because that mode decides
whether the `FR-WRITE-015` vote capability and the `docs/conduct-policy.md` §4
veto entries exist at all. `FR-WRITE-015` names three modes: a league vote,
commissioner review, and no review.

ESPN reports none of them. `docs/research/espn-read-capability-matrix.md` §4.1
diffed `mSettings`, the wider `allon` view and the settings write echo, and
`settings.tradeSettings` carries `allowOutOfUniverse`, `deadlineDate`, `max`,
`revisionHours`, `vetoVotesRequired` and `acquisitionBudgetTradingDisabled`.
There is no mode field in any of the three, so picking a different view does not
produce one.

The two numbers are also independent rather than a pair encoding a mode. Each
was written alone and read back unchanged, including `revisionHours: 0`
alongside `vetoVotesRequired: 2`, a combination ESPN's own league-manager form
does not offer. §4.9 wrote `vetoVotesRequired: 0` against the restored window of
24 hours and read that back too, so both of the pairs the form withholds are
states a league can actually hold.

So the mode is a project inference whichever way it is taken, and the choice is
which inference. That is a decision rather than an observation, which is why
`OQ-ESPN-07` sent it here.

Three facts bound it. ESPN's league-manager menu offers a review period of one,
two or three days, or **No Trade Review**, and a separate votes-to-veto count
(`knowledge/espn-mechanics/trades.md`, `TRAD-C12` and `TRAD-C07`). The wire
field is an hours count, reading `24` on the observed league and on all six
league templates, so the menu's day options are `24`, `48` and `72` and No Trade
Review has nowhere else to land. And a trade under review carries
`processDate = acceptedDate + revisionHours` on the pending record before
anything has processed (§7.6), so a window of zero hours processes the trade at
the moment it is accepted, leaving no interval in which a vote could be cast.

## Decision

### Three modes, and the window outranks the threshold

- **League vote**, where the review window is above zero **and** the veto
  threshold is above zero. There is an interval in which to vote and a count of
  votes that overturns a trade. This is the configuration §7.6 exercised end to
  end: a vote from a team party to nothing landed in `teamActions`, a second
  vote met the threshold, and the trade was cancelled.
- **No review**, where the review window is zero, whatever the threshold says.
  A trade processes at acceptance, so a threshold beside it is a number no vote
  can ever reach.
- **Unknown**, where the window is above zero and the threshold is zero. ESPN
  accepts and stores that pair, §4.9 wrote it and read it back, and its own form
  does not offer it. No trade has been seen under one, so what it does is a
  guess either way: it could mean voting is switched off, or that any single
  vote carries. §4.9 reads it the first way in passing, which is the inference
  `OQ-ESPN-07` says belongs in a decision rather than in a research record.

### Unknown is not a league vote

Only the first branch releases anything. Both of the others withhold the vote
capability and take the §4 veto entries out of context, so the derivation can
enable only on a positively established pair. That asymmetry is the point of
deriving at all: the expensive failure is casting a public vote against a named
manager in a league where the setting did not authorize one, and the cheap
failure is declining to vote in a league that would have allowed it.

### Commissioner review is not one of the modes

ESPN's football product configures no such thing. A league manager's authority
over a trade is standing rather than selected: they may push a trade through,
veto it, or uphold it regardless of the vote, and that power is present under
every value of the two fields, alongside a league vote rather than instead of
one (`knowledge/espn-mechanics/commissioner-and-platform-controls.md`,
`LMGR-C09`). `FR-WRITE-015`'s three-way framing describes a setting ESPN does
not have. Its operative clause is unchanged: the capability is released only
where the mode is a league vote, and it is absent rather than idle otherwise.

## Consequences

- The derivation lives with the league read, so the mode arrives wherever the
  settings do: the semantic read, the settings tool the agent calls, and the
  ambient reference block it reads every turn.
- The two integers stay on the record beside the mode. The window is the
  deadline a review workflow derives its decision point from, and the threshold
  is what a tally is measured against, so collapsing them into the mode alone
  would lose both.
- A league that switches review off mid-season moves to no review on the next
  read, and any pending trade stays under the settings in force when it was
  accepted (`TRAD-C14`). Nothing here reconstructs that: a trade already under
  review is read from its own record rather than from the current settings.
- Unknown reaches the agent as unknown rather than as an absence, so a league in
  that state gets a reason for the silence instead of a veto subject that never
  comes up.

## Reconsideration triggers

Revisit when:

- ESPN adds a mode field to any settings view, which would make the whole
  derivation unnecessary;
- a trade is observed under `revisionHours: 0` and does not process at
  acceptance, which would break the reasoning that puts that value in no
  review;
- a trade is observed under a positive window with `vetoVotesRequired: 0`,
  which would replace the unknown branch with whichever reading it turns out to
  be;
- the league-manager form is seen offering a review period this mapping does
  not cover, such as a value below a day.

## Alternatives rejected

- **Read the mode from the threshold alone.** A threshold above zero with no
  window to cast a vote in reads as a league vote and releases the capability
  into a league where no vote is possible, which is the expensive direction.
- **Treat a positive window with a zero threshold as no review.** It withholds
  the capability correctly and states something unobserved as fact. The window
  still holds the trade for its full length under that pair, so calling it no
  review misdescribes what the agent would see.
- **Ask the owner for the mode during setup.** They would read it off the
  league-manager page holding the two fields this already reads, it adds a
  question to a workflow that is not a precondition for correct operation, and
  the answer goes stale silently when the setting changes.
- **Leave the mode unestablished and release nothing.** This is the current
  state, and it withholds the capability in every league including the ordinary
  one ESPN defaults to, which is a review window of a day with a real threshold.
