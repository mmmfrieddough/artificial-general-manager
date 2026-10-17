# ADR 0102: ESPN cookies are installed before their turn and never reach the model

**Status:** Accepted
**Date:** October 17, 2026
**Amends:** [ADR 0022](0022-telegram-espn-credential-rotation.md), [ADR 0028](0028-owner-setup-skill.md), [ADR 0054](0054-hand-written-telegram-command-menu.md)

## Context

ADR 0022 had the owner paste `SWID` and `espn_s2` into the private Telegram
chat for the agent to pass to a connection tool. It accepted that the values
would reach the model provider and the transcript, and a later decision kept
transcripts for a whole season. So `espn_s2`, which on its own authorizes reads
and writes on the owner's ESPN account, sat in the agent's database twice per
rotation, in the owner's message and in the tool call. Anyone or anything later
reading that database held a working login, including an agent working from a
copy of it, which might act on it believing it held a test account.

Measured against the pinned release: a hook on inbound dispatch sees the
message before any turn runs and can let the turn go ahead, and a hook on
transcript writes can rewrite a message before it is stored. The turn reads the
message from what was stored, so a rewrite there is also what the model sees.

## Decision

The owner still sends both cookies in one ordinary message, in whatever form
they paste them. Before the turn is dispatched, the context plugin finds the
cookie by its shape, checks the pair with ESPN with the same checks the
connection tool applied (staged, accepted by ESPN, and where a league is bound,
still managing the recorded team), and installs it.

The plugin then masks the owner's messages before every transcript write,
replacing anything shaped like `espn_s2` with what ESPN made of that pair. The
turn goes ahead on the stored message, so the agent reads that the pair was
accepted, refused and why, or not installed and why, and carries on with setup
in the same turn. It never sees a value.

The connection tool that accepted a pair leaves the model's catalog. The model
has no way to receive a value, so a tool for passing one on is unreachable.

ADR 0054's requirement that every Telegram menu entry name a skill is dropped.
What it guarded against was an entry naming nothing the installation runs, which
reaches the model as bare text and fails silently. A check that the menu and
what it names agree covers that without saying what an entry may be.

## Consequences

- The values no longer reach the model provider, the transcript, its search
  index, or the Gateway's log at its default level. Verbose logging previews
  inbound Telegram text. Telegram's own history still holds the owner's
  message, as ADR 0022 accepted.
- A copy of an installation's agent database carries no ESPN credential from a
  rotation made after this change. Rotations made before it are still in
  transcripts written then, until retention removes them.
- Setup and rotation take the same messages they did before.
- The cookie is recognized by its shape. A value pasted truncated or
  reformatted is neither installed nor masked; ESPN does not accept such a value
  either.
- The runtime holds an inbound message in its shared state database until it
  is handled and then clears it. The cleared bytes stay in that database's free
  space until reused or vacuumed: no query returns them, and the agent's own
  database never holds them.
