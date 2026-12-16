# ADR 0134: The agent runs on GPT-6.3 Astra

**Status:** Accepted; amends ADR 0105 on which GPT model runs
**Date:** December 16, 2026
**Evidence:** turns in the test league against `openclaw` 2026.9.6 and
2026.11.33 on the ChatGPT subscription route, and OpenAI's published usage
estimates

## Context

ADR 0105 passed on Astra, OpenAI's largest model, because its allowance on a
ChatGPT plan was a fraction of what a standing agent with scheduled work needs:
5 to 45 messages per five hours on Plus for GPT-6 Astra. OpenAI has since
released GPT-6.2 Sol and GPT-6.3 Astra, and gave 6.3 Astra three times 6.2
Astra's included usage on Plus, Pro, and Business with no end date. It now
estimates 18 to 150 messages per five hours on Plus for 6.3 Astra against 17 to
180 for 6.2 Sol. Per token Astra still costs four times Sol, and credits bought
beyond the allowance get no increase.

The same two owner requests, sent to each model in the test league, reached the
same decisions on 6.1 Sol, 6.2 Sol, and 6.3 Astra. Astra also drew on the news
and recent results in its context, which neither Sol did, and needed fewer
model calls. With the system prompt cached, its turns drew between level with
Sol's and half as much again from the allowance.

## Decision

The conversation runs on `gpt-6.3-astra` at the same `medium` thinking.
`gpt-6-luna` still writes the compaction summary.

This returns to ADR 0017's choice of OpenAI's largest model, which ADR 0105 had
narrowed to the one OpenAI recommends for agentic work. The choice rests on
Astra's included usage: if it falls back to Astra's credit rate, ADR 0105's
reason returns, and the agent moves to the current Sol. Until an extended-stable
release lists the model, the configuration defines it.

## Consequences

- Astra reads its system prompt from cache only when the release sends it as
  input, which only OpenClaw's catalog can ask for. Until the pinned release
  lists the model, that rests on OpenClaw's remote catalog, which is not
  pinned. The exposure is accepted rather than guarded: turns still work
  without it, and a first fetch that fails costs at most six hours of uncached
  turns before the release tries again.
- At `medium` Astra rarely reasons: the test turns spent 0 to 21 reasoning
  tokens where both Sols spent hundreds.
