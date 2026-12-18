# ADR 0137: The recorder keeps the game-day inactive lists

**Status:** Accepted; amends ADR 0026 and ADR 0114
**Date:** December 17, 2026

## Context

A club's inactive list, published about ninety minutes before its game, settles who plays: on the 2019 to 2025 official reports every regular declared inactive sat, and an active Questionable regular sat about one time in a hundred. ADR 0026 has Fantasy Data read the current lists on request, and the agent reads them through a tool, but nothing keeps them. The chance a player sits reads the week's other events from the recorder's history, and the lineup tools have no list to read; only lists that were kept can later be measured against what happened.

## Decision

The recorder reads NFL.com's game-day inactive lists every five minutes, with no login, while a game kicks off within the next three hours, and keeps each club's list for the game, keyed by season, week, and club under ESPN's abbreviation: each player's name and position as published. A club whose list is read as empty is not kept, since every club declares inactives and an empty list is an article still to be filled. With no game that close, the attempt is kept as not due.

This amends ADR 0026: the history holds each list as the polls saw it, to within five minutes, and the agent's tool still reads the current lists as before. It amends ADR 0114 with the source.

## Consequences

- During each window of games, the installation reads NFL.com's sitemap and up to three articles every five minutes.
- The chance a player sits reads the kept list for his game: an inactive player is held out, and an active one in doubt counts at the measured rate.
