# ADR 0114: The recorder runs in every installation, and the agent may read its history

**Status:** Accepted; supersedes ADR 0081 and amends ADR 0011 and ADR 0012  
**Date:** December 5, 2026

## Context

ADR 0081 moved the projection recorder off the host because its first version read the league's player pool with the agent's credentials, one week per read: about four gigabytes a day from the agent's account and address. The recorder has since read ESPN's PPR league template instead, which needs no login and returns every future week in one read, about half a gigabyte a day at a poll every five minutes. Polling that way from a cloud address for 67 days saw no errors and one 62-minute gap.

The record has become something the product needs, not only analysis material. The season model is to run as of a past time, from inputs recorded as they changed. Whether ESPN has taken a game into a player's projections becomes a direct check of the record rather than an inference. And an owner asks how and when a player's projection changed, which ESPN cannot answer, since it keeps only the latest. The agent could not answer either: ADR 0011 keeps historical projections out of its context, and ADR 0081 kept the record out of its reach.

Of about 20,000 polls, 283 saw a change, and ESPN's batches landed at every hour and on every day of the week.

## Decision

The recorder is a service of every installation, installed and supervised as the events service is: on a dedicated host, on a machine of its own, and in the development installation alike. It starts with the installation, bound or not, since the template needs no league.

Every five minutes each of its sources reads on its own, with its own error handling, so one failing never stops another. Every attempt is kept whatever came of it, as read or failed, and each value a read gave is kept where it differs from the last kept for it, with the attempt that first saw it. Values are kept exactly as the source gave them, and nothing derived from them is stored. One source reads today, ESPN's PPR league template, with no login: each player's projected stat line for every week still to come, his season and rest-of-season projections, his details (name, NFL team, position, eligible slots, injury status, and when ESPN last had news on him), and ESPN's ownership across every league, the share owning and starting him. The template's weekly rankings and written outlooks are left out: they are most of each read, and nothing needs them.

Its liveness is the installation's: where a health collector runs, it alarms when no attempt has been recorded for six polls, or when a source has gone six polls without a successful read, and the recorder reports to no check of its own.

The standalone recorder's record is not adopted, since this history keeps a format of its own. A one-time conversion carried that record, all but its opponent ratings, into an installation's history, and the standalone recorder then stopped (`tools/projection-history`). What the record never kept, such as players' positions and names, ownership, and injury statuses before October 3, 2026, begins with that installation's own reads.

The agent may read the recorded history when it asks for it: for a player it names, each recorded change to his weekly, season, and rest-of-season projections and to his injury status, dated by the poll that first saw it. This amends ADR 0011's rule that historical projections are not retained in agent context, and ADR 0012's that local state holds only a projection's latest value and the time a different one was first seen, since each installation now keeps the history beside them. The history enters no prompt unasked, and ADR 0011's rules against adjusting ESPN's projection and against projection-error histories in the agent's context are unchanged.

## Consequences

- Each installation's own address makes the template reads, which ADR 0081 had kept apart from the agent. Whatever ESPN did about the polling would reach the agent too.
- The record grows all season, about 200 megabytes over the first 67 days, and is kept whole rather than capped, since a cap would lose the record it exists to keep.
- The history keeps no points. ESPN's stat lines are every league's, so the history the agent reads is scored by its own league's rules with the position recorded for the player then, which reproduces ESPN's projection for that league.
- An installation records only while it runs. A machine that sleeps leaves gaps the polls show, and a dedicated host's record goes with it at teardown unless copied off.
- The analysis of how projections move reads an installation's history (`tools/projection-history`).

## Alternatives rejected

- Polling on a schedule, or less often. ESPN's batches land at any hour, so no schedule would catch them, and a slower poll only notices a change later, which matters most before Sunday's kickoffs.
- Keeping the recorder standalone. Its record would serve only whoever ran it, and no installation's agent or model could read it.
- Keeping the standalone recorder's format, which an installation could have adopted as it was. It keeps a row for each week of every poll and nothing for a read that failed, the template's PPR points that the stat lines already determine, and the NFL team only beside a projection change. Every source the recorder is to take on, the injury report, weather, league data and ESPN's season simulation among them, needs each attempt kept and its values kept on their own.
- Recording the bound league's opponent ratings. Only a member can read them, so every poll would use the installation's login, for figures that need no login to rebuild: each is a defense's average fantasy points allowed per game to a position in the league's own scoring, and a test league's rebuilt exactly from the weekly results ESPN's template serves and the league's rules (`docs/research/espn-read-capability-matrix.md` §11.3).
