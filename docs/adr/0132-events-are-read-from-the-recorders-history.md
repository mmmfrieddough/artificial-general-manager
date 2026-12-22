# ADR 0132: Events are read from the recorder's history

**Status:** Accepted; amends ADR 0006, ADR 0076, ADR 0114, and ADR 0127; amended by ADR 0150; supersedes ADR 0090  
**Date:** December 14, 2026

## Context

The events service polled ESPN every five minutes with the owner's login for what ADR 0076 lists: the league activity feed, the settings, two periods' transactions, what is pending, and the owner's lineup, with more reads to name what a message mentions, and NFL.com's weekly report at hourly checks. It kept a checkpoint for every subject it announced. Since ADR 0127 the recorder keeps all of it every poll except the feed.

The feed was the source of every move and of each trade's stages. The owner's transaction records name the players of a trade only where the owner is party to it; another team's trade leaves the owner nothing but answers that name no one. The pending view names its players while it is under review, every team's roster says which of its players arrived by trade, and every member reads each veto vote as a record of its own, stamped when it was cast.

## Decision

The events service reads only the recorder's history, and holds no ESPN login. It keeps one cursor per bound league, the latest attempt in the history whose events were delivered, and advances it once delivery is acknowledged. A league's cursor starts at the latest attempt once the league has been read whole, so what the first read keeps is not news, and whatever the history kept while the service was down goes out in one message.

ADR 0076's events are read from:

- a move by any team: the transaction records, each the first time it is kept;
- a trade offered to or by the owner, and its ending without a trade: the owner's transaction records;
- a trade accepted, with its review end: the trade first kept under review in the pending view;
- a veto vote: its record, replacing ADR 0090's pending tally;
- a trade vetoed: the league manager's veto, or the vote that brings the votes to the league's threshold, as the trade leaves review;
- a trade executed: its players arriving by trade on the rosters, whether or not the trade was seen in review;
- a league setting changed: the settings record, each value that differs;
- a watched player's ESPN status: the league template's player record;
- a watched player's NFL.com row: the week's filings as the recorder keeps them, at the first poll after a club files, in place of the hourly checks;
- ESPN refusing the stored credentials, and accepting them again: the recorder keeps a league read ESPN refused the login for as refused, and the service reports the first one and the first read after it that got past the login.

The history gains what these need. The template's read keeps each NFL club's abbreviation, which a player is joined to his report row on. A transaction ESPN's own job filed keeps the job's name where a member's login id goes, which is how a lapse is told from a withdrawal; no login id is kept.

## Consequences

- The owner's login carries the recorder's reads alone, and an event reaches the agent within a recorder poll, as before.
- A message names teams, not the member who acted, since the history keeps no member's name.
- The feed filed a team's rename, a division move, and a member joining or leaving with the settings. None of them is a league setting, and none wakes the agent.
- A trade accepted and ended within one poll is announced only if it executed, and one that left review for any reason but a veto or its execution is not announced.
- A setting ESPN changes on its own would be announced as a change. None has been seen.
