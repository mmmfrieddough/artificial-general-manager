# ADR 0184: Fill the missing player's role on each simulated play

**Status:** Accepted
**Date:** December 28, 2026

## Context

ESPN can rule a player out while still projecting a full game for him. Removing him from every draw of a ball carrier or target inflated the shares of everyone else. In 25 games without a lead back, that put the quarterback at 7.1 carries against 3.6 observed. An injury during a game leaves the same question about the remaining work.

## Decision

Keep the play and first draw its usual participant. If an unavailable back, wide receiver, or tight end would have taken it, give it to an available player at his position. A player who returns can immediately take his own work again. Leave the existing rotation for a lopsided score in place.

Split carries by projected carries and backs' targets by projected targets. Allow an unlisted back a third of the missing carries and half the missing targets. Those were the shares of the gains that went to newly projected backs in ESPN's revisions. Giving all the work to backs already projected put their average at 15.9 carries against 12.5 observed. With no projected replacement, the unlisted player takes it all.

For wide receiver and tight end targets, give a teammate projected for fewer than four targets four times the weight of one projected for four or more. Allow one unlisted reserve alongside them. In 2026 projection revisions, teammates in those groups who kept their projections gained on average 29% and 7% of the withdrawn targets apiece. ESPN also introduced receivers it had given no work.

The promotion estimates in ADR 0147 answer what a particular player's line could become. They may leave work unresolved or describe competing replacements. A simulated play needs exactly one recipient even with several players missing.
