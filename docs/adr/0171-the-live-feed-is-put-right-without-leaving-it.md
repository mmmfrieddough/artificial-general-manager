# ADR 0171: The live feed is put right without leaving the connection

**Status:** Accepted. Amends ADR 0165
**Date:** December 25, 2026

## Context

ADR 0165 had the recorder connect again for a whole new document whenever a change seemed to belong to another game, when a game started or ended, and every half hour. During the first live games it followed, nearly every such reconnect was a false alarm: ESPN first lists an extra point under a negative id, sets a clock back by a second, and announces it when it moves a finished game. The new document often held the same entry, so the recorder left again and waited longer each time, up to a minute with no updates. The entry with the negative id was also kept as the game's first play, which left the game without a moment to go on from until the next kickoff.

ESPN saves the whole document after every three changes at most, seconds apart during most of a game, and says so on the same connection (`docs/research/espn-live-game-and-news-surface.md` §1.4.1).

## Decision

The recorder stays connected and takes the next whole document ESPN saves when a change cannot be placed, when a message is missing, and when a game starts or ends. Until that document comes, it keeps nothing from a copy it doubts. It connects again only when the connection fails, goes silent, or has given no document to trust for a minute, and once a day between games to read the season afresh.

An extra point's first entry is passed over, and the kick is counted once ESPN adds it to the touchdown's play. A clock may go back by up to one percent of a game, 36 seconds, and a game ESPN moves is followed by its id.

## Consequences

- A change that does land on the wrong game costs the few changes until the next whole document, not a new connection.
- A reorder ESPN does not announce, seen once with several games under way, is still caught by the checks ADR 0165 made.
