# ADR 0102: ESPN cookies are installed before their turn and kept out of the transcript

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

Measured against the pinned release: a hook on inbound dispatch sees a Telegram
message before its turn runs and can let the turn go ahead, and a hook on
transcript writes can rewrite a message before it is stored. The turn itself is
sent the owner's words as Telegram delivered them, so a rewrite on the way to
the transcript does not reach the model for that turn.

## Decision

The owner still sends both cookies in one ordinary message, in whatever form
they paste them. Before the turn is dispatched, the context plugin finds the
cookie by its shape, checks the pair with ESPN with the same checks the
connection tool applied (staged, accepted by ESPN, and where a league is bound,
still managing the recorded team), and installs it. The turn is told what ESPN
made of it, and the agent carries on with setup in that turn.

Every transcript write replaces anything shaped like `espn_s2` with the same
note, in every role's text, so the stored conversation never holds a cookie.

The model may still see the value in the turn that carries it. That exposure is
the one ADR 0022 already accepted, and this decision does not try to remove it.

The connection tool that accepted a pair leaves the model's catalog. The plugin
installs the pair before the agent is asked anything, and a tool call would put
the value into a stored assistant message.

ADR 0054's requirement that every Telegram menu entry name a skill is dropped.
What it guarded against was an entry naming nothing the installation runs, which
reaches the model as bare text and fails silently. A check that the menu and
what it names agree covers that without saying what an entry may be.

## Consequences

- The transcript and its search index hold no cookie from a rotation made
  after this change. Rotations made before it are still in transcripts written
  then, until retention removes them.
- Setup and rotation take the same messages they did before.
- The cookie is recognized by its shape. A value pasted truncated or
  reformatted is neither installed nor masked; ESPN does not accept such a value
  either.
- Only a message arriving through a channel's inbound dispatch is installed
  from. A message injected through the Gateway's own chat interface, as the
  development tooling does, is masked but not checked.
- The runtime's shared state database keeps its own copies of inbound Telegram
  messages: the ingress queue until a message is handled, and the channel's
  bounded cache of recent messages. Those hold the value as sent.
- Telegram's own history still holds the owner's message, as ADR 0022
  accepted.
