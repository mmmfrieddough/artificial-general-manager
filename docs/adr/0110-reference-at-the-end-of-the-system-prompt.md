# ADR 0110: The current fantasy reference sits at the end of the system prompt

**Status:** Accepted; amends ADR 0012 and ADR 0075
**Date:** October 18, 2026

## Context

ADR 0012 placed the current reference after completed history and ahead of the
latest trigger, and the build put it inside the turn's user message, removed
from the transcript once the turn ended. ADR 0075 argued that this cost only
the reference itself, uncached, at each turn start, and that the system prompt
would cost more.

The subscription route reads its prompt cache back only to the end of an
earlier request whose whole input the new request begins with, or to the end of
the tools or of the instructions. It offers no way to mark a cache point of its
own. A block that leaves its message once the turn ends makes every earlier
request differ from the next turn's, so every turn start re-sent the whole
conversation history uncached, whether or not the reference had changed. The
research record on the subscription route's prompt cache, dated October 18,
2026, has the measurements.

## Decision

The reference is the last thing in the system prompt, after the owner's
approvals, and is still rebuilt before every outer turn and held for all of
that turn's model calls. Its own times name days rather than minutes, so a
league where nothing changed renders the same reference from one turn to the
next; each message already carries the current time.

A history item at the start of the conversation was rejected. Live data there
reads as something established at the start of the conversation, the runtime
offers no such slot without a plugin that takes over history assembly and
compaction, and the cache it would keep on a changed reference is only the
instructions, small beside the history either position loses.

## Consequences

- An unchanged reference leaves the whole conversation readable from cache at
  a turn start. A changed one re-sends the instructions and the history after
  it, as every turn start did before.
- The reference carries system-prompt authority. Its fence, which marks
  everything inside as data written by ESPN or by league members, is now the
  only thing separating that text from instructions, where before it sat at
  the owner's level as well.
- How often the reference changes between turns decides how much of the cache
  survives in practice: a league during games changes it often, and a quiet one
  rarely.
