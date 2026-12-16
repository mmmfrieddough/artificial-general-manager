# ADR 0077: Compact after the reply is delivered, in safeguard mode

**Status:** Accepted; supersedes ADR 0055; amended by ADR 0133, under which a
turn that crosses the threshold inside a tool loop compacts before its next
model request
**Date:** September 26, 2026
**Evidence:** replays of the deployed host's own session against 2026.9.6
while answering issue #443

## Context

ADR 0055 moved compaction to `default` mode because, on the release pinned
then, `safeguard` switched off the only trigger that ran after a turn and left
every compaction in front of an incoming message. `default` mode's trigger
runs after the answer is written but before it is delivered, and ADR 0055
accepted that wait on a measurement of 3.3 seconds. That measurement was taken
with the threshold lowered so that an almost empty history compacted.

On the deployed history a compaction takes about 100 seconds, most of it the
model writing a summary that has grown to the release's size limit. The owner
waits for all of it. On the first owner message after the move to 2026.9.6 it
also failed: the summary requests run under the model idle watchdog, whose
deadline for a new request counts from the last tool call, so a second summary
request started 119.7 seconds after the last tool call had 0.3 seconds to
answer. The run was aborted and the finished answer was discarded.

2026.9.6 schedules compaction as maintenance once a reply has been delivered.
`safeguard` mode leaves compaction to that maintenance and switches the
in-turn trigger off.

## Decision

Set `compaction.mode: "safeguard"`, and leave its summary quality audits at
the release's default.

## Consequences

- The reply arrives before compaction starts. Replayed on the host's session,
  the reply came back in 34 seconds and a 99-second compaction ran afterwards.
- A message sent while that maintenance runs cancels it, and the session is
  compacted before that message is answered. Replayed, that message waited
  110 seconds, about what every threshold-crossing turn waited before.
- Compaction no longer runs under a turn's idle watchdog, so the failure above
  is unreachable except through overflow recovery, which needs the provider
  to reject a prompt.
- `safeguard` re-distills the previous summary and fits it to a budget, where
  `default` mode's update instruction preserves everything and the release
  then cuts the summary at its size limit, dropping its most current sections.
  One replayed summary came out at 14,226 characters with every section
  intact.
- Summary audits add model calls after delivery. Nobody waits for them.
- ADR 0018's aim of compacting at a completed-turn boundary holds, and the
  wait it did not address is gone.
