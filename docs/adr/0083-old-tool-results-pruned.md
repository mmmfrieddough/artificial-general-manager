# ADR 0083: Old tool results are pruned from the prompt

**Status:** Accepted; amends ADR 0065's note that pruning is off for this provider  
**Date:** October 2, 2026  
**Relates to:** ADR 0018 (compaction headroom), ADR 0077 (compaction after delivery)

## Context

Tool output is most of what fills the session. On the deployed host one
waiver conversation took the prompt from 17,000 tokens after a compaction to
231,000 two replies later, almost all of it ESPN player reads. Every
compaction is a minute or two of model calls, and a message that arrives during
one waits for it, so how fast the session refills decides how often the owner
waits.

ADR 0018 named tool-result growth as the trigger for revisiting pruning, and
ADR 0065 recorded pruning as off for this provider. The release leaves it off
by default for everything but Anthropic, but it does prune the ChatGPT Codex
route once it is switched on.

## Decision

Turn on the release's tool-result pruning, `cache-ttl`, at its own default
interval.

## Consequences

- Five minutes after the last model request, a tool result over 4,000
  characters reaches the model as its first and last 1,500 with a note giving
  its full length. Above half the route budget, older results are replaced by a
  placeholder. The last three replies and their results are never touched, and
  the stored transcript keeps everything.
- Replayed locally over six tool-heavy turns with the interval shortened, the
  session ended at 117,500 tokens against 182,000 without pruning, so
  compaction comes later and less often.
- The agent can no longer see the middle of an old lookup. It reads ESPN again
  when it needs a value, which is already what it does; a mechanics module read
  in an earlier exchange is trimmed the same way, and ADR 0065's rule that a
  specific claim reads the module again is what covers it.
- A pruning pass changes the prompt the provider has cached, so the request
  after one cannot reuse the cached prefix. It happens only after a gap of five
  minutes or more.
