# ADR 0096: Listed depth is read on demand, and NFL moves ride with the headlines

**Status:** Accepted; amends ADR 0062 on which enrichment reads are admitted
**Date:** October 14, 2026

## Context

ADR 0062 admitted ESPN's general NFL enrichments one field at a time, each with
a named consumer, and admitted a tool only behind a fact the reference renders.
It also recorded those endpoints as refused under the client string this project
pins. That refusal no longer stands: the host serves the HTTP library's own
identity.

The five enrichments have now been placed. Roster and list status is already
carried by ESPN's designation on every player, game status belongs to the week's
games, and attributed notes are the player notes. That leaves listed depth and
NFL transactions.

## Decision

**Listed depth is a read with no rendered fact behind it.** A depth rank on a
player row adds little, because ESPN's projection already reflects his role.
What a manager needs is who takes over when a starter is hurt, which is asked at
that moment. The tool reads one or a few clubs, at the slots a fantasy lineup
starts, in the order ESPN lists them. It is that listing and nothing more: not
a statement of who gets the snaps, and never an authority over a designation,
an inactive list, or a projection.

**NFL transactions appear with the headlines** when they concern something the
reference shows: a move naming a player it carries, at his position, or any
move filed by the club of a defense it carries. A defense is the one club the
reference shows as a row of its own; reading "a club it shows" as every club in
the week's games would carry the whole feed. The window is one fantasy week. A
tool returns the same week for the clubs asked for, so a turn can read the rest
of a club's moves, such as who it signed after losing a starter.

Both are ESPN's own words and attributions. Neither may claim a complete
transaction ledger or an independent depth authority.

## Consequences

- The Fantasy Data surface gains a tool that no rendered fact requires. The
  admission test for this kind of read is a decision the agent makes at the
  moment it needs the answer, named in the record that admits it.
- A move that spells a player's name differently from the league, or files him
  under an unexpected position word, is missed rather than guessed at. The tool
  still returns it.
- The ESPN Site host is read under the library's identity and every other page
  under the browser identity, so this source's reads hold two clients over one
  cache.
