# ADR 0177: The live odds are kept

**Status:** Accepted. Amends ADR 0138. Amended by ADR 0193 and ADR 0197
**Date:** December 27, 2026

## Context

The season odds the reference shows are kept, but the matchup page's live odds were gone as soon as newer ones took their place. The queue keeps only the newest state of a week and the last one answered. After a slate of games nothing said what the page had shown, or how long each play took to show.

The recorder's history has what it takes to play a past moment out again. That gives what a model says about it with all of its runs, not the figure that was shown with the runs there had been time for, or when.

## Decision

The odds of the current week's matchups are kept beside the season odds, with the moment of the state they are about, when they were computed, their run count, and the model's version.

For each state the first answer is kept, then one each time the runs have doubled since the last kept, and the one with every run. An answer is never replaced.

The model's version no longer counts the environment of the process, which the live model's reached: a service manager changes it at every start, so each start looked like a new model.

Odds that cannot be kept cost the record those odds, and the page nothing.

## Consequences

- How far the page was behind a play, and how its odds did against the results, can be measured for any slate since.
- Between two kept answers of a state the page showed others, each on less than twice the runs of the one before it.
- A restart can keep one answer more than the rule asks for.
- They are not capped, for the reason the season odds are not.
- Nothing reads them back yet.

## Alternatives rejected

- Every answer: several a second during games, and one every few seconds while a week is refined between polls, which differ from their neighbors by less than their own error.
- Leaving old states on the queue, which is kept small so that a slice can be claimed quickly.
