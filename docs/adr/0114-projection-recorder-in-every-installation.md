# ADR 0114: The projection recorder runs in every installation, and the agent may read its history

**Status:** Accepted; supersedes ADR 0081 and amends ADR 0011 and ADR 0012  
**Date:** December 5, 2026

## Context

ADR 0081 moved the projection recorder off the host because its first version read the league's player pool with the agent's credentials, one week per read: about four gigabytes a day from the agent's account and address. The recorder has since read ESPN's PPR league template instead, which needs no login and returns every future week in one read, about half a gigabyte a day at a poll every five minutes. Polling that way from a cloud address for 67 days saw no errors and one 62-minute gap.

The record has become something the product needs, not only analysis material. The season model is to run as of a past time, from inputs recorded as they changed. Whether ESPN has taken a game into a player's projections becomes a direct check of the record rather than an inference. And an owner asks how and when a player's projection changed, which ESPN cannot answer, since it keeps only the latest. The agent could not answer either: ADR 0011 keeps historical projections out of its context, and ADR 0081 kept the record out of its reach.

Of about 20,000 polls, 283 saw a change, and ESPN's batches landed at every hour and on every day of the week.

## Decision

The recorder is a service of every installation, installed and supervised as the events service is: on a dedicated host, on a machine of its own, and in the development installation alike. It starts with the installation, bound or not, since the template needs no league.

It polls every five minutes and keeps what the standalone recorder kept, in the same form: each change to a player's projection for every week still to come, with its stat lines, each change to his season and rest-of-season projections and to his injury status, and a record of every poll. Where a league is bound, it also keeps that league's opponent ratings, which only a member can read, using the installation's credentials. A refused credential fails only the ratings. Its liveness is the installation's: where a health collector runs, it reads the latest poll and, where a league is bound, the latest ratings read, holding each to the same staleness, and the recorder reports to no check of its own.

An installation that already keeps a standalone record adopts it with its recorder stopped: the record is restored into the history path through SQLite rather than copied over it, so nothing a previous file left beside it is read over the record, and the recorder starts again, continuing it. The standalone recorder keeps polling until the installation's has, so the swap leaves no gap. A deploy installs and starts the recorder in one step, so the record cannot go in place before its first start.

The agent may read the recorded history when it asks for it: for a player it names, each recorded change to his weekly, season, and rest-of-season projections and to his injury status, dated by the poll that first saw it. This amends ADR 0011's rule that historical projections are not retained in agent context, and ADR 0012's that local state holds only a projection's latest value and the time a different one was first seen, since each installation now keeps the history beside them. The history enters no prompt unasked, and ADR 0011's rules against adjusting ESPN's projection and against projection-error histories in the agent's context are unchanged.

## Consequences

- Each installation's own address makes the template reads, and its own account the ratings reads, which ADR 0081 had kept apart from the agent. Whatever ESPN did about the polling would reach the agent too.
- The record grows all season, about 200 megabytes over the first 67 days, and is kept whole rather than capped, since a cap would lose the record it exists to keep.
- The template's points are PPR's, but its stat lines are every league's, so the history the agent reads is scored by its own league's rules, which reproduces ESPN's projection for that league.
- An installation records only while it runs. A machine that sleeps leaves gaps the polls show, and a dedicated host's record goes with it at teardown unless copied off.
- The standalone recorder is retired, and the analysis of how projections move reads an installation's record.

## Alternatives rejected

- Polling on a schedule, or less often. ESPN's batches land at any hour, so no schedule would catch them, and a slower poll only notices a change later, which matters most before Sunday's kickoffs.
- Keeping the recorder standalone. Its record would serve only whoever ran it, and no installation's agent or model could read it.
