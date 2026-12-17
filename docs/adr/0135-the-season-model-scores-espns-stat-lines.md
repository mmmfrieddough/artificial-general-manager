# ADR 0135: The season model scores ESPN's projected stat lines by the league's rules

**Status:** Accepted; amends ADR 0011 on where the season model's points come from
**Date:** December 17, 2026

## Context

ADR 0011 makes ESPN's league-applied pregame projection the forecast. ESPN
publishes one set of projected stat lines and scores it by each league's rules,
sending the total and the stats behind it but no points per stat. A question
about other scoring, such as touchdowns worth twice as much, needs the stats
scored again; multiplying the total cannot answer it.

Scoring a stat line by the league's own rules reproduces ESPN's total. Over
every rostered line of one league's season, ESPN's points were rebuilt to within
1e-6 at every position, defences and kickers included, and in a test league on
December 17, 2026 the largest gap over every rostered player in the current
week and the two after it was 5e-9.

ESPN answers a league read with one week's projections, so the season odds read
each remaining week separately. ESPN's template league answers every week in one
read, with the same stat lines and its own points.

## Decision

The season model scores each player's projected stat line itself, by the
league's rules unless a run sets other rules for some categories. ESPN's total
is no longer one of its inputs. This is not a competing forecast: in the
league's own rules it is ESPN's figure, and under other rules it is a
hypothetical about the format, not about the player.

The later weeks' stat lines come from one read of the template rather than one
league read per week.

## Consequences

- Any stat line can be scored the same way: one ESPN pulled, and later the lines
  the model draws for itself.
- A category no projected stat line carries scores nothing under any rules, as it
  does in ESPN's own total.
- How far results land from a projection still follows the scored figure alone,
  whatever rules produced it.
