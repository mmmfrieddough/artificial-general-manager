# ADR 0096: Listed depth is read on demand, and NFL moves ride with the headlines

**Status:** Accepted; amends ADR 0062 on which tools are admitted; amended by ADR 0120, under which a tool needs no decision to serve
**Date:** October 14, 2026

## Context

ADR 0062 admitted ESPN's general NFL enrichments one field at a time, each with
a named consumer. Its parity rule was written both ways: a fact the reference
renders must have a read behind it, and a fact nothing renders gets no tool.
Only the first was intended, so the agent can always check what it is shown. It
also recorded those endpoints as refused under the client string this project
pins. That refusal no longer stands: the host serves the HTTP library's own
identity.

The five enrichments have now been placed. Roster and list status is already
carried by ESPN's designation on every player, game status belongs to the week's
games, and attributed notes are the player notes. That leaves listed depth and
NFL transactions.

## Decision

**Parity runs one way.** Every fact the reference renders has a read the agent
can check it with. A tool needs no rendered fact behind it, and ADR 0062's
clause saying otherwise is withdrawn.

**Listed depth is read on demand and not rendered.** A depth rank on a
player row adds little, because ESPN's projection already reflects his role.
What a manager needs is who takes over when a starter is hurt, which is asked at
that moment. The tool reads one or a few clubs, at the slots a fantasy lineup
starts, in the order ESPN lists them. It is that listing and nothing more: not
a statement of who gets the snaps, and never an authority over a designation,
an inactive list, or a projection.

**NFL transactions appear beside the headlines, league-wide, at the positions a
fantasy lineup starts.** The headlines carry the stories ESPN ranks highest;
what the transaction feed adds is the long tail, and the part of it a manager
can act on is a change in who plays at QB, RB, FB, WR, TE or K anywhere in the
league, which is also where waiver opportunity comes from. Moves that only
sign a player to a practice squad or release him from one are left out; an
elevation for a game or a promotion to the active roster stays, because it
changes who plays. Linemen, defenders and specialists are left out too: nearly
all of those moves are backups, the feed does not say which are starters, and
ESPN's projections already reflect the few that are. That keeps the block to
roughly 400 to 1,400 tokens a week in season, against 2,300 to 3,500 for the
whole feed. The window is one fantasy week. A tool returns everything the clubs
asked for filed that week.

Both are ESPN's own words and attributions. Neither may claim a complete
transaction ledger or an independent depth authority.

## Consequences

- A tool is admitted on the decision it serves. Absence from the catalog is
  still the primary control, so each one is still argued for where it is added.
- A starting lineman or defender placed on injured reserve does not reach the
  reference. The tool still returns it.
- The ESPN Site host is read under the HTTP library's identity and every other
  page under the browser identity, so a read now says which one it sends.
