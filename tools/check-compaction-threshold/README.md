# Compaction threshold check

Fails when the agent configuration stops producing a post-turn compaction
trigger, or produces one outside the intended utilization band.

```console
$ node tools/check-compaction-threshold/check.mjs
compaction threshold: mode=default, post-turn check enabled, fires at 222001 of 272000 tokens (81.6%).
```

It imports the pinned release's own `resolveEffectiveCompactionMode`,
`applyAgentAutoCompactionGuard`, and `shouldCompact` rather than restating
their arithmetic, so a release that changes any of them fails here instead of
silently changing when the owner waits.

Four things switch the post-turn check off, and each looks inert in the
configuration:

- `compaction.mode` resolving to `safeguard`, which moves every compaction in
  front of an incoming message. That was the measured behaviour before
  ADR 0055, at 42.4 seconds.
- `compaction.mode` being absent at all. The release rewrites an absent mode to
  `safeguard` before the runtime reads it, so deleting the line is the same
  edit as setting it.
- `compaction.reserveTokensFloor` being set. It is a floor under
  `reserveTokens` rather than a separate threshold, so raising it puts the
  pre-run check below the post-turn one.
- a configured context engine that owns compaction, or an active model the
  release treats as silent-overflow-prone.

The band is 80 to 85% of the route's active budget, which is what the
compaction requirement in `docs/product-spec.md` asks for.
