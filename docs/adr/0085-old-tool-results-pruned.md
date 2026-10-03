# ADR 0085: Old tool results are pruned from the prompt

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

- Once five minutes have passed since the gateway's last model request, and
  the history is past about 30% of the route budget, a tool result over 4,000
  characters reaches the model as its first and last 1,500 with a note giving
  its full length. Past half the budget, older results are also replaced by a
  placeholder until it falls back below half. The stored transcript keeps
  everything.
- Only results behind the third most recent model message are touched, and
  every tool-call round is a model message, so a pass can trim lookups from the
  previous exchange as well as older ones.
- The first request after a gateway restart never prunes, because the clock is
  kept in the running process.
- On a copy of the host's session at 213,000 tokens, the second of two
  questions five minutes apart went out at 77,600 tokens with 24 results
  trimmed, and answered correctly from what was left. Replayed over six
  tool-heavy turns with the interval shortened, a session ended at 117,500
  tokens against 182,000 without pruning. Compaction comes later and less
  often.
- The agent can no longer see the middle of an old lookup. It reads ESPN again
  when it needs a value, which is already what it does; a mechanics module read
  in an earlier exchange is trimmed the same way, and ADR 0065's rule that a
  specific claim reads the module again is what covers it.
- A pruning pass changes the prompt after the first trimmed result, so the
  request after one can reuse the provider's cache only up to that point. It
  happens only after a gap of five minutes or more.
