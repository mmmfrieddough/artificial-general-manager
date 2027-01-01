# ADR 0197: The matchup page shows what moved the odds, play by play

**Status:** Accepted. Amends ADR 0177 and ADR 0193
**Date:** December 31, 2026

## Context

During games the page is glanced at on a phone and left open on a laptop. It answers who is ahead, what just changed, and what is still to come. The page put both dials, every game's last play in ESPN's words, and the notes on the model in one column, and its header took a third of a phone's screen. Only the last play to move each game was there, and that was gone after a restart.

## Decision

Each matchup has the same page, chosen from a strip at the top, and all of them can be seen at once. Nothing is addressed to the owner: teams are named, and a play is given to the team it helped.

The chance of winning is the one thing always on show. The projected margin is a flat copy of its dial until it is opened. Under them come the last play worth a point, both teams' points so far and still expected, and then the games, the plays, or the players.

What every play did is kept with the odds, including what is too small for a number elsewhere, so the plays can be gone through afterwards and a restart loses none already counted. One that cannot be told from none is shown without a color. A kept play takes each closer estimate, and one ESPN has taken back is not shown.

A play's reason is the change in what the matchup's starters are expected to score, from the same runs as its effect and by the same rule for when a number is given and held. Nothing is inferred from the play itself.

Plays are worded from ESPN's type and yards for them and the names in its text, since that text runs to several lines. Its own first sentence stands in for a play of no usual kind.

The graph runs from certain for one team to certain for the other, with even in the middle, and narrows only when it is zoomed. More plays are marked the closer it is.

## Consequences

- Plays from before this was kept have no effects, and neither does one that arrived with a change of projections. They are listed where they are known.
- Saying what each player is expected to score adds about 2 milliseconds to the 107 an answer takes on a development machine.
- The page asks for the week so far each time it connects, and adds to it from the stream.

## Alternatives rejected

- What changed since the page was last opened: it has to guess what had been seen, and the graph and the plays say it already.
- A reason read off the play, such as that it was against a starter's defense: it can be true of a play that moved the odds for another reason.
