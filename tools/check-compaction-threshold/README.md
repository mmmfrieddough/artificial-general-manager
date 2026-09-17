# Compaction threshold check

Fails when the agent configuration stops producing a post-turn compaction
trigger, or produces one outside the intended utilization band.

```console
$ node tools/check-compaction-threshold/check.mjs
compaction threshold: openai/gpt-5.6-sol mode=default, post-turn check enabled, reserve 20000, fires at 252001 of 272000 tokens (92.6%).
```

It imports the pinned release's own `resolveEffectiveCompactionMode`,
`applyAgentCompactionSettingsFromConfig`, `applyAgentAutoCompactionGuard`, and
`shouldCompact` rather than restating their arithmetic, so a release that
changes any of them fails here instead of silently changing when the owner
waits. Each module and each export is located by the source it contains,
because the release ships one hashed chunk filename and one single-letter
export name per build and both move every time.

The reserve is the release's, not this configuration's.
`applyAgentCompactionSettingsFromConfig` raises the runtime's own value to a
floor and caps it at a quarter of the route budget, so the only thing that
moves the trigger is `contextTokens`. A `compaction.reserveTokens` key fails
here as well as in config validation, which rejects the whole configuration
rather than ignoring the key.

Three things switch the post-turn check off, and each looks inert in the
configuration:

- `compaction.mode` resolving to `safeguard`, which moves every compaction in
  front of an incoming message. That was the measured behaviour before
  ADR 0055, at 42.4 seconds.
- `compaction.provider` being set, which forces safeguard mode.
- a configured context engine that owns compaction, or an active model the
  release treats as silent-overflow-prone.

The band is 90 to 95% of the route's active budget. That is what the pinned
release's own reserve produces against this route rather than a figure this
project chose; ADR 0072 records why it is accepted.
