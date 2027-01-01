# ADR 0111: This week's lineup is also chosen for the chance of winning the matchup

**Status:** Accepted; amended by ADR 0124 and ADR 0194
**Date:** November 24, 2026

## Context

The lineup audit recommended the highest-projected legal lineup and nothing
else. The calculated win chance already adds the correlation between players
in the same NFL game, a quarterback and his own receiver being the largest
positive one, but only `fantasy_calculate_win_chance` reported it, and only for
the lineups set in ESPN. A choice between two starters a fraction of a point
apart, where one shares a game with another starter, could be answered only by
someone noticing it and asking, and then not by any tool.

The win chance spreads results around ESPN's projection rather than replacing
it, so it is a calculation on ESPN's figure under ADR 0011 and not a competing
forecast.

## Decision

`fantasy_optimize_current_lineup` keeps the highest-projected lineup and also
returns the lineup with the best win chance against each of three lineups the
opponent might field: the lineup as set, the lineup as set with its obvious
faults fixed, and its best lineup by points. An obvious fault is a seat that is
empty or holds a starter who is ruled out, has no game, is projected at zero, or
has no projection. The search covers lineups within two substitutions of the
highest-projected one, since each substitution gives up points for spread and a
lineup further away is never worth it.

The lineup audit recommends the lineup against obvious fixes, and against the
lineup as set for an opponent seat whose lock the run is the last look before.
The tool takes no input for that and gives no advice: which answer to act on is
the skill's.

`fantasy_calculate_win_chance` takes a named lineup for either side, and
`fantasy_evaluate_trade` plays the opponent's lineup with its obvious faults
fixed, so this week's chance means the same thing across the tools.

Averaging the chance over the three opponent lineups with a probability that
each is fielded was rejected: nothing measures how often managers fix their
lineups, and a weight chosen without that would read as measured.

## Consequences

- Most weeks every answer is the same lineup. Where they differ, the gain is a
  fraction of a point of win chance, worth having only because it costs the
  agent no attention.
- The win chance is the objective for this week's matchup only. Points still
  count where they count for themselves, such as a points-for tiebreaker.
- `fantasy_compare_lineup_scenarios`, `fantasy_find_week_targets`, and the
  reference's matchup block are unchanged and still work in points or in the
  lineups as set.
