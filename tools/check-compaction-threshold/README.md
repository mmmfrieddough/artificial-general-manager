# Compaction threshold check

Fails when the agent configuration would compact inside the turn rather than
after the reply is delivered, or would compact outside the intended
utilization band.

```console
$ node tools/check-compaction-threshold/check.mjs
compaction threshold: openai/gpt-6.3-astra mode=safeguard, compacts after delivery, reserve 20000, fires at 204001 of 272000 tokens (75.0%).
```

It imports the pinned release's own `resolveEffectiveCompactionMode`,
`applyAgentCompactionSettingsFromConfig`, `applyAgentAutoCompactionGuard`, and
`shouldCompact` rather than restating their arithmetic, so a release that
changes any of them fails here instead of silently changing when the owner
waits. Each module is located by the source it contains and each export by
the function's own name, because the release ships one hashed chunk filename
and one single-letter export name per build and both move every time.

Two edits put compaction back in front of a reply, and each looks inert in the
configuration:

- `compaction.mode` resolving to anything but `safeguard`, including an absent
  mode, which this release resolves to `default`. That keeps the release's
  compaction inside the turn, where the owner waits for the whole summary and
  the model idle watchdog can abort a slow one along with the finished answer.
- `compaction.enabled: false`, which turns off the maintenance that compacts
  after delivery, so every compaction waits for the next message instead.

A configured context engine fails as well, because one that owns compaction
takes it away from that maintenance.

The reserve is the release's, not this configuration's.
`applyAgentCompactionSettingsFromConfig` raises the runtime's own value to a
floor and caps it at a quarter of the route budget, so the only thing that
moves the trigger is `contextTokens`. A `compaction.reserveTokens` key fails
here as well as in config validation, which rejects the whole configuration
rather than ignoring the key. The maintenance compacts at the route budget less
that reserve, capped at three quarters of the budget, and `shouldCompact`
applies the same threshold.

One compaction inside the turn is the release's own, and no configuration
reaches it short of turning compaction off: a turn whose context crosses the
threshold during a tool loop compacts before its next model request. It cannot
hold a written reply, because no request follows the final answer.

The band is 70 to 80% of the route's active budget. The pinned release
compacts at three quarters of the budget whatever the reserve, so that is its
figure rather than one this project chose; ADR 0133 records why it is
accepted.
