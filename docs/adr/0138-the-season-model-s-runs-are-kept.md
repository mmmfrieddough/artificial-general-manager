# ADR 0138: What the season model said is kept, under a version taken from its code

**Status:** Accepted; amended by ADR 0158, ADR 0161, and ADR 0177
**Date:** December 18, 2026

## Context

The season model's odds move as the league does, and the model itself changes often. The agent should be able to say how the odds moved and what the model said when a decision was made, but each run's answer was gone once it was shown. Recomputing a past moment from the recorded inputs answers what today's model says about it; only an answer kept at the time is what the agent saw and acted on.

The reference showed a hand-set formula version beside its odds, and it never changed: not through two changes to the code that plays the season out, nor through many to the stages before it. Whether a change touches the model is hard to judge by hand, since the lineup rule the model's managers follow is the code the lineup tools run, and a version that misses a change would let results cached under it pass for a later model's.

## Decision

- The season odds computed for the league as it stands, the ones the reference shows, are kept: each team's chance of the playoffs, a bye, and the title, with when the league was read, the run count and seed, and the model's version. A run is kept only where one of those differs from the run in force before it, and a kept run is never replaced. A run with anything set, or one the agent asks for, is not kept, so the series has one writer at one run count and moves only where the league or the model did.
- The kept runs are a record of their own beside the recorder's history, which holds only what sources said, and they are not capped, for the history's reason: a cap would throw out the oldest, which a question about the season needs.
- The model's version is a digest of what its code does: everything of this project's own that the stages and the season's play-out reach, taken as compiled code with its constants. Comments, a docstring's wording, type hints, local names, and code the model never reaches leave it as it is. It replaces the hand-set formula version.
- The agent reads the kept runs through the season model tool, as of a time or as a series since one. Each run names the version that computed it, so a change the model made is not taken for one the league made.

## Consequences

- Until something else runs the model on each change of the league, the reference keeps each turn's odds, so the record holds what the agent was shown, when it was shown it.
- A change to the model starts a new version, and its first run is kept even where the odds are the same. So does a change only to the shape of a record the model is handed, such as a field added to an ESPN record, adding or removing a docstring or a line break inside an expression in the model's code, and a Python release that compiles the same code differently.
- The kept runs are lost with the host, as the history is.
