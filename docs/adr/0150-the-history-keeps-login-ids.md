# ADR 0150: The history keeps members' login ids

**Status:** Accepted; amends ADR 0127, ADR 0132, ADR 0139, and ADR 0149
**Date:** December 22, 2026

## Context

ADR 0127 left the login id of every member out of the recorder's history, and the records after it followed. None of them gave a reason. The id is what ESPN joins a member to his teams, his moves, and his entries in the activity feed by, so without it the history could not say who did something, and a team rebuilt from it was missing its owners.

## Decision

The history keeps login ids wherever ESPN gives them: a team's owners, the member who filed a transaction, and the members an activity feed topic and its messages name.

A login id is not a secret within a league, since ESPN sends every member's to every other member. It does not sign anyone in without the session cookie that goes with it, which the history never holds. What an id does open is ESPN's public list of the fantasy leagues its account plays in, which every member of the league can already look up.

The reference still names no team for a settings change, since the league manager makes it rather than a team.

## Consequences

- Records kept before this gain the id only where the recorder still reads them, at its next poll: the teams, the feed, what is pending, and the transactions of the current scoring period and the one before it. An older transaction stays without one.
- An event is still raised once, since a record kept again under the same id is not a new one.
- A copy of a history file, a host's provider backups included, identifies the league's members by account as well as by name.
