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

Two settings are what it watches, and both look inert:

- `compaction.mode`. Anything resolving to `safeguard` switches the runtime's
  post-turn check off, which moves every compaction in front of an incoming
  message. That was the measured behaviour before ADR 0055, at 42.4 seconds.
- `compaction.reserveTokensFloor`. It is a floor under `reserveTokens` rather
  than a separate threshold, so raising it puts the pre-run check below the
  post-turn one and takes compaction back off the turn boundary.

The band is 80 to 85% of the route's active budget, which is what the
compaction requirement in `docs/product-spec.md` asks for.
