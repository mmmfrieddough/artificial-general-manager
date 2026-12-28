# ADR 0182: Keep live injury reports separately from player stats

**Status:** Accepted. Amends ADR 0165
**Date:** December 28, 2026

## Context

FantasyCast can change or withdraw a player's injury note without changing his stats. Even the designation beside the note can disagree with its text. A report's date does not say when it reached the live game.

## Decision

Keep each game's FantasyCast reports as ESPN gives them, including the designation and note together, at the first read that sees each change. Keep a withdrawal when the game still appears without that report. A lost connection or a week leaving the feed says nothing about a player's return. On reconnecting, pass over copies older than the last message kept this season so a replay cannot undo a change.

A replay can then compare the reports with play descriptions and the fantasy player pool's separate injury status as each stood at the time. Deciding whether the player can play again belongs to the forecast.
