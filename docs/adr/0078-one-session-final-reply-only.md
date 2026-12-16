# ADR 0078: Every input reaches one session, and the final reply is the only voice

**Status:** Accepted; supersedes ADR 0032's delivery and speech decision and ADR
0066; amends ADR 0006 on the session and queue mode an injection uses, and ADR
0056 on inbound queue mode and loudness; amended by ADR 0080, which puts the
wake and the agent's jobs on this path, and by ADR 0133, under which an
injection follows a running turn rather than joining it  
**Date:** September 27, 2026  
**Evidence:** measured against a local gateway on the pinned release, and read
from the deployed host's store, while answering issue #409

## Context

Events ran in a session of their own beside the owner's conversation, so the
agent reasoned about them without it and an approval could land where nothing
was proposed.

Whether an event's conclusion reached the owner depended on timing rather than
on the conclusion. An injection that started its own run answered back to the
connection that sent it, which had closed; one that queued behind a busy run was
replayed by the follow-up runner, which routes to the owner's chat. On the host,
the first event of each burst was dropped and the rest delivered: a flipped
matchup and a waiver recommendation were lost while four no-op notes arrived.
The agent never used the messaging tool ADR 0032 made its voice on those turns,
and the release's own prompt told it that its final text was delivered.

The release also requires a visible reply on any turn it treats as the owner
speaking. When the agent declines after using a tool, the release writes a reply
itself, in a separate model call that carries no instructions.

## Decision

**Every input joins the owner's main session.** An event injection names it, so
the agent sees the conversation and the conversation sees the event.

**A turn's final reply is the only thing that reaches the owner.** The messaging
tool is denied. An injection requests delivery to the owner's chat, so every
event turn's reply is delivered however the injection met the session.

**Silence is the agent's explicit choice.** An injection marks itself as system
input, which the release treats as not requiring a reply, and the operating
contract tells the agent to end a turn with nothing worth saying in the silent
reply, and never to do so on a turn holding an owner message.

**An injection steers into a turn already running**, so an event arriving during
the owner's turn is part of that turn and the agent weighs both before answering
once.

## Consequences

- Steering runs one way. An owner message arriving during an injected turn waits
  for it to end, because the release compares the two turns' tool authority and
  derives part of it from the injecting connection's identity, which an
  injection cannot set.
- An injection steering into another injection's turn has a reply forced out of
  it, because the release counts the tool calls that steering skipped as
  failures. Bursts are what make this likely, and one message per poll makes it
  rare.
- There is no quiet message. A final reply always alerts.
- The reconciliation wake and the agent's own jobs are not on this path yet, and
  until they are the wake has no way to reach the owner.

## Reconsideration triggers

- The release lets an owner message steer into an injected turn, or lets an
  injection declare the owner as its sender.
- The release stops counting steering-skipped tool calls as failures.
- Messages the owner would not have wanted appear, or a conclusion that should
  have been said is not.

## Alternatives rejected

- **Suppressed delivery with the messaging tool as the voice (ADR 0032).** It
  fails silently both ways: a conclusion the agent writes as its reply reaches
  nobody, and the prompt tells it otherwise.
- **Delivering events as heartbeat wakes.** Silence works there without the
  system-input marker, but a wake never steers, shows a typing indicator
  whenever it can speak, and assembles a different context from an ordinary
  turn.
- **Queueing injections behind a running turn instead of steering.** It avoids
  the forced reply between injections, but then nothing steers in either
  direction.
