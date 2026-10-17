# ADR 0102: ESPN cookies reach the installation through a command no model turn sees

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

Measured against the pinned release: a plugin command is answered by the
Gateway without a model turn, and its handler receives the raw arguments. Sent
through the Gateway's own chat interface, the command's message is still written
to the transcript; sent from Telegram it was not, though nothing promises either.
A hook on transcript writes can rewrite a message before it is stored, and the
rewrite also reaches the model, which reads the turn from what was stored.
Masking alone would leave the agent with nothing to install.

## Decision

The owner sends both cookies in one message to a chat command the context
plugin registers. Its handler installs the pair with the same checks the
connection tool applied: staged, accepted by ESPN, and where a league is bound,
still managing the recorded team. It replies with the outcome and neither value.
No model turn runs on the message.

The plugin also rewrites the owner's messages before every transcript write,
masking the command's arguments and anything shaped like `espn_s2`. The command's
own message is stored masked, and a cookie pasted into ordinary chat is masked
before the agent sees it, so it installs nothing and the agent sends the owner
to the command.

The connection tool that accepted a pair leaves the model's catalog. The model
has no way to receive a value, so a tool for passing one on is unreachable.

The command has an entry in the Telegram menu, and ADR 0054's requirement that
every entry name a skill is dropped. What it guarded against was an entry naming
nothing the installation runs, which reaches the model as bare text and fails
silently. A check that the menu and what it names agree covers that without
saying what an entry may be. Tapped bare, the command replies with what to send.

The setup skill still guides retrieval, routes on the connection status, and
binds the league. It tells the owner what to send and picks up from the status
once the owner comes back.

## Consequences

- The values no longer reach the model provider, the transcript, its search
  index, or the Gateway's log at its default level. Verbose logging previews
  inbound Telegram text, the command included. Telegram's own history still
  holds the owner's message, as ADR 0022 accepted.
- A copy of an installation's agent database carries no ESPN credential from
  a rotation made after this change. Rotations made before it are still in
  transcripts written then, until retention removes them.
- Setup takes one more message: the owner returns to the agent after the
  command to choose a league. A rotation against a bound league needs nothing
  further.
- The masking is a pattern over the owner's text and is best effort. A value
  pasted truncated or reformatted can escape it outside the command, though
  never inside it.
- The runtime holds an inbound message in its shared state database until it
  is handled and then clears it. The cleared bytes stay in that database's free
  space until reused or vacuumed: no query returns them, and the agent's own
  database never holds them.
