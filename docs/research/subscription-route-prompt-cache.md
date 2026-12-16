# The subscription route's prompt cache

**Research date:** October 18, 2026
**Scope:** what the ChatGPT subscription route
(`chatgpt.com/backend-api/codex/responses`) reads back from its prompt cache,
what that means for a block that changes every turn, and where such a block
can sit without discarding the conversation's cache. Measured with requests
carrying the fields `openclaw` 2026.9.6 sends (at `reasoning.effort: low`,
where an installation sends `medium`) on `gpt-6.1-sol` and `gpt-6-luna`, and
against a development installation. The read-back tests ran over both the
websocket and the HTTP SSE transport; the later tests over HTTP SSE only. Not a
specification, and it authorizes no feature.

## Evidence state

The read-back rule, the rejection of explicit breakpoints, and the behaviour
of a block at the start of history are **Observed**: controlled requests with
the provider's own `input_tokens` and `cached_tokens`. That the current
reference placement discards the history at every turn start is **Observed**
in a development installation, with only the reference toggled. The cost
figures from a long-running installation are **Derived** from its recorded
per-call usage. How the plan's usage meter weighs cached tokens is
**Inferred** from that installation's figures against its usage page. Why the
route behaved differently on September 1, 2026 is **Untested**.

## The read-back rule

A request reads cache only up to one of two points:

- the end of an earlier request, under the same `prompt_cache_key`, whose
  entire input is a prefix of the new one, less a trailing segment of about
  80 tokens and rounded down to a 128-token step (shortfalls of 79 to 205
  tokens observed);
- a fixed point at the end of `tools`, or one at the end of `instructions`.
  The route renders `tools` first: with `tools` dropped, the same
  `instructions` came to 3,646 input tokens against 9,385 with them.

A prefix the new request shares with an earlier one but that ends partway
through it is not reused, however long. Reads come in 128-token steps.

Each test used its own key, fixed `instructions` and twelve tools, and filler
items of about 4,000 tokens each (`B2` is `B` with its second half replaced).
Requests were sent on October 18, 2026, 17:11 to 17:20 UTC.

| test | requests | cached on the last |
| --- | --- | ---: |
| shared start, different third item | [A,B,C] then [A,B,D] | 9,216 |
| shared start, item half changed | [A,B,C] then [A,B2] | 9,216 |
| longer earlier request | [A,B,C,D] then [A,B,X] | 9,216 |
| block removed from an earlier message | [A, REF1+M1] then [A, M1, reply, REF2+M2] | 9,216 |
| append only | [A,B] then [A,B,C] then [A,B,C,D] | 17,152 then 21,248 |
| an older request still counts | [A,B], [A,X], then [A,B,C] | 17,152 |

Under longest-prefix matching the first and third would have read through `B`
(about 17,300), the second through half of `B` (about 15,300), and the fourth
through `A` (about 13,300). 9,216 is the end of `instructions`, after `tools`:
lengthening the instructions by about 560 tokens moved it to 9,856. Every test
ran on `gpt-6.1-sol` over both transports, and two were repeated on
`gpt-6-luna`; the figures were the same throughout. Three of 36 reads that
should have hit returned 0, on both transports.

This is not what the route did on September 1, 2026. A capture on
`gpt-5.6-sol` then showed healthy reads advancing in 1,024-token blocks to the
last block below the previous prompt, and one session whose read held at
29,184 while its prompt grew to 59,196. Microsoft's Azure OpenAI documentation
for GPT-5.6 and later describes a default mode with one cache point on the
latest message and says the 128-token rounding of earlier models no longer
applies. It does not mention a point at the end of `instructions` and `tools`,
and the reads here still come in 128-token steps.

## Explicit breakpoints are rejected

Every model the route lists returned HTTP 400 over HTTP SSE, and
`gpt-6.1-sol` and `gpt-6-luna` also over the websocket, for a request carrying
`"prompt_cache_breakpoint": {"mode": "explicit"}` on an `input_text` block:
`gpt-6.1-sol`, `gpt-6-astra`, `gpt-6-sol`, `gpt-6-luna`, `gpt-reserve`,
`gpt-5.6-sol`, `gpt-5.6-terra`, `gpt-5.6-luna`, and `codex-auto-review`.

```
{"error":{"message":"prompt_cache_breakpoint is not supported on this model",
 "type":"invalid_request_error","param":"prompt_cache_breakpoint",
 "code":"invalid_parameter"}}
```

Adding `"prompt_cache_options": {"mode": "implicit"}` was rejected naming
`prompt_cache_options` instead, on all nine; `"mode": "explicit"` was tried on
`gpt-6.1-sol` only, with the same result. Each of those requests also carried a
breakpoint. Neither field is available, and nothing else in the request marks
a cache point, so the route offers no way to choose one.

## What a per-turn block does to the cache

The current fantasy reference is prepended to the user message that starts a
turn and is dropped from that message once the turn ends. Within the turn
every call contains the one before it, so the cache reads nearly all of it. At
the next turn the earlier message is sent without the block, no earlier
request is a prefix of the new one, and the read falls to the end of
`instructions`.

In a development installation, with the same session and build:

- with the reference, every turn start after the first (6 of 6) read 35,968
  tokens, the end of `instructions` and `tools`;
- without it, 40 of 44 turn starts read the whole history. The other four were
  the first after switching it off, and three where tool-result pruning shrank
  an earlier result; those read back to the end of `instructions` or to the
  last request ending before the pruned result. Turn starts after each pruning
  round and after a gateway restart read the whole history.

The capture showed the first difference at exactly the earlier turn's user
message in every pair; in the last, its text was 10,247 characters with the
reference and 68 without. Three of
the six consecutive pairs of references were byte-identical, so the history is
discarded whether or not the reference changed. The only differences in the
other three were two minute-resolution timestamps.

Over four weeks on a long-running installation (September 19 to October 18,
1,577 model calls), calls within a turn read 94% of their prompt from cache
and turn starts read 32%. Turn starts carried 56.5 million of the 64.5 million
uncached input tokens. Some turn-start loss is the provider dropping the
cache entirely, which rises with the idle gap: 4% of turn starts under two
minutes after the last call read nothing, against 76% after more than an
hour. Turn starts that also lost the history between October 4 and October 15,
before that installation carried the reference, are not explained.

## Where a per-turn block can sit

The same block placed as the first input item, right after `tools` and
`instructions`, either as a tool call with its result or as a developer
message, and appended to the end of `instructions` (October 18, 2026, 18:02 to
18:28 UTC). Each test sent [A, M1] and then [A, M1, reply, M2], with the block
in its position in both:

| block in the second request | tool result | developer message | end of `instructions` |
| --- | ---: | ---: | ---: |
| unchanged | 15,616 of 15,796 | 15,616 of 15,775 | 15,616 of 15,771 |
| changed | 9,216 | 9,216 | 5,632 |

The route accepted every form, and the model answered normally. An unchanged
block keeps the whole conversation readable wherever it sits. A changed one
loses everything after it: as a history item it keeps `tools` and
`instructions`, and at the end of `instructions` it keeps only `tools` (5,632
is the end of `tools`). The history-item results matched on two `gpt-6-luna`
runs and on `gpt-6.1-sol`, apart from one full miss on `gpt-6.1-sol` that a
repeat read as 9,216; the end-of-`instructions` results are two `gpt-6-luna`
runs for the change and one for the unchanged case.

## How the plan meter counts cached tokens

On the installation's own five-hour windows between October 9 and 11, the
usage page's percentage divided by that window's calls weighted at the credit
rates (`gpt-5.6-sol`: 100 credits per million fresh input tokens, 10 cached,
500 output) came to 0.277 to 0.281 in eight of nine windows. Weighting cached
tokens at the fresh rate gives the same ratio a coefficient of variation of
6.6% across those windows, against 0.4% at the credit rates. The meter appears
to discount cached tokens as the credit rates do, so a cache miss costs plan
allowance, not only credits. The cached share varied only from 57% to 66%
across those windows, and in the installation's windows from October 11 at
19:35 UTC the ratio fell to 0.06 to 0.14, so the meter's scale changed and
this is an inference rather than a measurement.

## Models that never cache `instructions`

Added December 16, 2026. `gpt-6.2-sol` and `gpt-6.3-astra` never read the
`instructions` field from cache. Against `openclaw` 2026.9.6, which sends the
system prompt as `instructions`, every call of an agent turn on either model
read cache to a fixed shortfall from the previous call's prompt: 21,634 tokens
on `gpt-6.2-sol` and 21,637 on `gpt-6.3-astra`, the system prompt's size, where
`gpt-6.1-sol` fell 3 tokens short. Against 2026.11.33, which sends the system
prompt as an input item for a model its catalog marks
`compat.cachesInstructions: false`, `gpt-6.3-astra` fell 3 tokens short as
well. A request whose input carried the system prompt as a `system` message was
refused with HTTP 400 and `System messages are not allowed`. These are
**Observed**: agent turns in a development installation on December 15 and 16,
2026, read from the provider's own `input_tokens` and `cached_tokens`.
