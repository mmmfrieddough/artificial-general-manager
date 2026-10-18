# ADR 0105: The agent runs on GPT-6.1 Sol, and GPT-6 Luna writes the compaction summary

**Status:** Accepted; amends ADR 0017 on which GPT model runs and ADR 0087 on
which model writes the summary
**Date:** October 17, 2026
**Evidence:** turns and compactions in the test league against `openclaw`
2026.9.6 on the ChatGPT subscription route

## Context

OpenAI moved Codex to the GPT-6 family in September 2026. It retired GPT-5.5
from ChatGPT sign-in on October 14 with GPT-6.1 Sol as the replacement, and
keeps GPT-5.6 available only while the rollout runs. On a subscription the
binding limit is messages per five hours rather than price. For GPT-6.1 Sol,
OpenAI's published Plus estimate is 15 to 160. GPT-5.6 Sol no longer appears
in that table, and the figures recalled for it elsewhere are lower.

GPT-6 Astra is the larger model. It costs five times as much per token as
GPT-6.1 Sol and gets 5 to 45 messages per five hours, a fraction of the
allowance a standing agent with scheduled work needs.

## Decision

The conversation runs on `gpt-6.1-sol` at the same `medium` thinking, and
`gpt-6-luna` writes the compaction summary in place of `gpt-5.6-luna`. The
context budget is unchanged: the native window is the same 1,050,000 tokens
and the long-context price tier still starts above 272,000.

The pinned release's catalog stops at GPT-6 Sol, so the model entry carries the
definition later releases ship for GPT-6.1 Sol. Without it every turn ran at
thinking `off`.

This amends ADR 0017's choice of OpenAI's flagship: the model is the one OpenAI
recommends for agentic work, not its largest.

## Consequences

- GPT-6.1 Sol reasons sparingly at `medium`: most calls in the test turns
  spent no reasoning tokens, where GPT-5.6 Sol and GPT-6 Sol spent about a
  hundred on the same question.
- Moving the pin to a release that lists GPT-6.1 Sol makes the stated fields
  restatements to remove.
