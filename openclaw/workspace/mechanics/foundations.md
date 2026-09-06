# Fantasy-football foundations and ESPN league types (MECH-FOUND)

## Core mechanics

A fantasy league is a fixed group of teams whose rosters are filled from real
NFL players at a draft. Each scoring period, a manager designates part of the
roster as the starting lineup; the real statistics those players generate are
converted into fantasy points by the league's scoring rules, and the totals
decide the matchup.

Everything else in this handbook is a rule about one of four things: **who may
be on a roster**, **who counts this week**, **how a stat becomes points**, and
**how a player moves between teams**.

ESPN runs two league types, and almost every "does the league allow…" question
resolves to which one is in play:

| | Standard (public) league | League Manager (LM) league |
| --- | --- | --- |
| Who controls the rules | ESPN | The League Manager |
| Customization | None | Nearly everything |
| Membership | Open to join | Invitation or shared link |
| Final authority in disputes | ESPN | The League Manager |

The practical consequence: in a Standard league a rule is a fact about the
platform, and in an LM league nearly the same rule is a *setting* that a person
may have changed, possibly mid-season. **This handbook states what a setting
means; current ESPN state supplies what a league has set.**
That division holds for every module that follows.

An LM league is private in the sense that it is not listed and cannot be
found, but it is not necessarily closed: besides per-person email invitations,
the LM can post a league invite link that anyone may use to join, first come
first served, until the league is full.

Standard leagues are built at 8, 10, or 12 teams; an older article calls them
10-team [contradictory]. LM leagues run 4 to 20.

An ESPN account may join up to 25 leagues per sport.

## Concepts and terminology

A **team manager** controls one team. The **League Manager (LM)** is the
creator of an LM league and its commissioner. A **scoring period** is the span
whose statistics a matchup counts — one NFL week by default. The **player
universe** is the set of real players a league may roster.

Fuller vocabulary, including on-screen abbreviations, is in `MECH-GLOS`.

## Controlling settings

Chosen at creation: league name, number of teams, scoring preference, draft
type, and draft date and time. In an LM league nearly all of these
remain adjustable within the lock schedule in `MECH-LSET`; in a Standard league
none of them are.

Divisions default to two and must be even in number, each holding at least two
teams and balanced in size. They can be changed until the league drafts, never
after, and they change the playoff schedule.

The player universe is LM-editable before the draft only, and changing it
resets every saved draft list. Players outside the universe join it once they
are officially added to an NFL team's 53-man regular-season roster.

## Lifecycle and timing

A league moves through preseason (created, filled, settings editable), the
draft, the regular season, the playoffs, and the offseason. Several settings
lock permanently at the draft, which makes the draft the hard boundary of
league configuration rather than a mere event — see `MECH-LSET`.

The standard season shape is fourteen regular-season weeks, fixed and
unalterable in Standard leagues, with playoffs following. See
`MECH-SCHD` for where the playoffs start and for LM-league flexibility.

## Legality and enforcement

One person may not control more than one team in the same league; violations
draw team cancellation and expulsion. This is enforced as conduct
policy rather than by the platform — see `MECH-COND`.

Leaving a league is only possible before the draft. Afterwards, a manager in a
Standard league cannot leave at all, and a manager in an LM league must be
removed by the LM.

## Interactions

League type is the precondition for most of this handbook. Where a module says
"LM may…", that capability simply does not exist in a Standard league, and
where it says ESPN sets a value, an LM league may have overridden it.

## Failure behavior

A Standard-league draft that has not filled by its start time is pushed back in
five-minute increments until the league fills, and ESPN may merge undrafted
leagues that do not fill; see `MECH-DRFT`.

## Edge cases

- **Knockout (elimination) leagues** replace head-to-head play with a
  total-points cut: the lowest-scoring manager each week is removed from the
  league and their players are released to the waiver wire. If two teams remain
  at the end, the one with the most points in the final week is champion.
- Settings submitted at Standard-league creation can afterwards only be changed
  by a league vote through League Referenda. Rescheduling an
  unfilled Standard draft is one such vote and needs at least six league
  members.
