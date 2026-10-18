# The subscription route's prompt cache, and why it stalls

**Research date:** October 18, 2026, from a wire capture taken on September 1,
2026
**Scope:** what the ChatGPT subscription route
(`chatgpt.com/backend-api/codex/responses`) reads back from its prompt cache,
and whether anything in the request explains the sessions where the cached
prefix stops advancing. Captured through `openclaw proxy run` against
`openclaw` 2026.7.1 on `gpt-5.6-sol` at `reasoning.effort: medium`, during a
real Telegram conversation against a test league. Not a specification, and it
authorizes no feature.

## Evidence state

The request and response bodies are **Observed**: every model call in the
capture was read back from the proxy's store and compared item by item. Token
counts are the provider's own `usage` figures. The bounds on how much of a
prompt had already been sent are **Derived** from those figures by arithmetic
alone, with no tokenizer. The cause of the stall is **Untested**: nothing on
this side of the wire can observe it.

Two parts of the exchange could not be compared. The proxy redacts
`authorization`, `session_id`, and `x-openclaw-session-id`, so whether any of
them changed between calls is **Untested**. And the capture holds no response
headers: every response event's header record is empty, so whether the
provider signals anything about cache routing there is **Untested** too.

## How the cache is read

The cached prefix covers `tools`, `instructions`, and `input` together, in that
order according to the per-field `usage.attribution` some responses carry, and
is read back in blocks: every non-zero `cached_tokens` in the capture is
512 + 1,024k (7,680, 12,800, 14,848, 17,920, 29,184, 31,232, 48,640, 57,856,
58,880). A healthy call reads the largest such figure at or below the part of
its prompt the previous call had already sent.

`cache_write_tokens` is 0 on all 26 completed responses, including a call that
read nothing and whose prefix the next call read to the last block boundary.
It says nothing about whether a write happened.

## What the request looks like from call to call

Every consecutive pair of calls within a session, healthy and stalled alike,
differs in at most two ways, apart from the heartbeat call described below:

- **The runtime-context message rides at the tail.** OpenClaw sends a user
  item headed `OpenClaw runtime context for the immediately preceding user
  message` as the last input item. Within a turn it is byte-identical and moves
  to follow each new tool result, and once the turn ends it is dropped from
  history. The rest of the previous request, with that item removed, is a
  strict prefix of the next.
- **The current turn's reasoning items change shape once the turn ends.**
  During their own turn they are replayed with the reasoning summary text and
  `"content": []`; from the next turn on, with `"summary": []` and no
  `content`. The `encrypted_content` is byte-identical throughout.

The cache reads past both. Call 2 read 17,920 tokens although its second input
item had changed shape, and call 4 read 29,184 past a changed item 7; both
changed items sit well inside what was read. The healthy calls 1 to 5 carry
both differences and read to the last block boundary available, as do the
within-turn calls of a cron job's session captured alongside it, which carry
the first.

Beyond those two, `instructions` (32,177 characters) and the 26 tool schemas
are byte-identical across calls 0 to 12, every other top-level field is
identical, and of the headers the proxy does not redact, only `traceparent`
and the turn id differ, as they do between every pair. The response objects
agree too: `prompt_cache_key` is the session id, `prompt_cache_retention` comes
back as `24h`, and `service_tier` is `auto` when the response is created and
`default` when it completes, on every call.

## The stall, at the wire

Agent session `fd44ab15-cdd2-40d4-bfdd-3d8e7b354eb4`, seven Telegram turns,
seven distinct ESPN read tools. The prefix advanced to 29,184 on call 4 and
read exactly that on every call through 12. "Already sent" is a lower bound on
how much of the call's prompt the call before it had sent verbatim. Within a
turn the runtime-context item is identical on both sides, so the rise in
`input_tokens` is exactly the items appended; across a turn boundary the bound
carries over unchanged, since history only grows and the reasoning reshape
does not move what is read.

| call | gap | input | cached | already sent, at least |
| ---: | ---: | ---: | ---: | ---: |
| 4 | 15.7 s | 30,258 | 29,184 | |
| 5 | 1.8 s | 32,642 | 29,184 | 29,184 |
| 6 | 11.3 s | 34,272 | 29,184 | 31,568 |
| 7 | 1.3 s | 34,551 | 29,184 | 31,568 |
| 8 | 10.4 s | 34,782 | 29,184 | 31,847 |
| 9 | 148.4 s | 35,097 | 29,184 | 31,847 |
| 10 | 2.0 s | 46,569 | 29,184 | 31,847 |
| 11 | 164.7 s | 47,447 | 29,184 | 43,319 |
| 12 | 1.7 s | 59,196 | 29,184 | 43,319 |

The derivation for the pair that straddles the freeze: call 5 read 29,184, so
the part of call 4 it shared (everything but the runtime-context item) is at
least 29,184 tokens. Call 5 appended a reasoning item, a tool call, and its
result inside the same turn, and its `input_tokens` rose by 2,384, so the part
of call 5 that call 6 shared is at least 31,568. Two more blocks, ending at
30,208 and 31,232, were available to call 6 and were not read. By call 12 at
least 14,135 tokens the previous call had sent were re-sent uncached.

Call 13 was a heartbeat in the same session, 98 minutes after call 12. The
heartbeat channel rewrites the end of `instructions` (the inbound metadata
names `heartbeat`, and a heartbeat section is added), but the tool schemas and
the first 31,331 characters of `instructions` were unchanged, and call 13 still
read nothing. The request does not explain that loss either. Call 14 then read
57,856 of call 13's 58,852, and calls 15 to 18 kept within about a block of the
previous prompt. So the pin ended at a full miss, and the same history that
sat past 29,184 in calls 6 to 12 was read without trouble once it was cached
afresh, which is evidence against a property of the prompt's content at that
position.

The issue's earlier note that the largest uncached jumps follow large tool
results is withdrawn. Under a pin, uncached input is the whole prompt minus a
constant, so whatever is appended adds to it one for one, and large tool
results make the largest jumps by construction. They are not a predictor: call
4 read the history behind the 40,000-character result in call 3 to the last
block boundary.

## What it means

Had something in the request body caused the stall, the pair that straddles it
would differ in a way the healthy pairs do not. It does not: the stalled and
healthy pairs carry the same two differences, and the cache demonstrably reads
past both. Together with the controlled runs that eliminated thinking level,
the gateway process, large tool results, prompt size, concurrent sessions, and
the previous stream's stop reason, nothing in the request bodies or the
unredacted headers distinguishes a stalled call. The stall is provider
behaviour, with the redacted headers the one part of the request left
unexamined.

On the subscription route it has no measured consequence: every recorded call
reports zero cost, nothing was rate limited, and the prompt sent is the same
either way, so context occupancy and compaction are unaffected. It would be
billed against a metered key, where uncached input costs the full rate.

The signal, when reuse looks poor, is `cached_tokens` against the part of the
previous call's prompt it shares: a call that reads a block below what was
already sent, as calls 6 to 12 did, is a stall. A healthy call falls short of
the whole previous prompt by under 1,024 tokens of block granularity plus the
runtime-context item at the tail, which moves on every call.
