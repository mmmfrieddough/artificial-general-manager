# ADR 0195: This week's lineups are judged on the matchup page's games

**Status:** Accepted. Amends ADR 0111 and ADR 0169. Amended by ADR 0198 and ADR 0200
**Date:** December 31, 2026

## Context

The agent's chances for this week's matchup came from a formula around ESPN's projections (ADR 0111). The matchup page's come from simulated NFL games (ADR 0169), which are clearly better once games are under way, so the agent and the page gave different figures, and the agent's was the worse one just when a late lineup is chosen. The games are in the memory of the service that plays them, where the agent's tools cannot reach them.

## Decision

The likeliest lineup to win and the chance of a named one are both counted on the page's games. The question goes to the service over the queue it already works through, as a run someone is waiting on. Each question is new and is answered on the newest state of the games, so a play that lands in between is counted rather than waited for.

The opponent is the one the page assumes: whoever has started stays, and the rest is its best projected lineup. ADR 0111 compared three lineups it might field. The model has one rule for every other manager, a second set of assumptions would give a second figure for the same matchup, and a seat that is never fixed counts as it is once its game starts.

Every legal lineup is tried, and the one that leads on half of the runs is measured on the other half, since the best of many is partly luck. The gain over the highest-projected lineup comes with its error, and the agent leaves the highest-projected lineup only for a gain of more than twice that.

The search is a tool apart from the highest-projected lineup, which is then never held up by the simulation.

Where there are no simulated odds, there is no chance and the reason is given. The formula never stands in, for the reason ESPN's figure does not on the page.

## Consequences

- The agent's chance is the page's for the same lineups. A question reads the rosters as they are, and the page follows at its next read of the league.
- A question delays the page's next answer by the time it takes to count, about a second on a development machine with the whole week open and far less late in it.
- The trade evaluation and the season odds keep the formula until their own replacements.

## Alternatives rejected

- **Simulating the games again for the question.** It takes far longer than the question is worth, and its figure would differ from the page's by luck alone.
- **Working the likeliest lineup out with every answer the page gets.** Nobody asks for most of them, and it would use rosters up to five minutes old.
