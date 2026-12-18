# ADR 0141: A deploy stops the gateway only for a repair the state still needs

**Status:** Accepted; amends ADR 0133
**Date:** December 18, 2026
**Evidence:** observed against `openclaw` 2026.11.33 from a local run

## Context

ADR 0133 has every deploy stop the gateway and run the release's state repair, expecting a deploy that installs no newer release to find nothing to do. It does find nothing: a second repair on state the same release has already repaired changes only timestamps. Finding it still takes about a minute on the host, and the release's credential commands, one of which decides whether to seed a credential, refuse to run while the gateway holds the state. Once the install moved ahead of both, so that a new release could never start on state an older one wrote, every deploy kept the agent down for about four minutes, and the liveness check, pushed every five, reported the stopped gateway on nearly every deploy.

## Decision

A deploy stops the gateway only when the state needs the repair: when the pinned release is not installed, or is not the one whose repair last succeeded on the host, or when the credential store is empty or cannot be read. The deploy records the release after each successful repair, so a release that a failed deploy installed is still owed its repair. It asks whether the store holds a credential with the gateway running, through the status command, which reads the store without writing it and answers while the gateway holds the state. A read the installed release cannot answer, as with configuration written for a newer release or state it has not migrated, takes the repair path without a seed, since the repair is what settles both. Only then does it stop the gateway, install the release, seed a credential into an empty store, and run the repair, as ADR 0133 describes. Otherwise the gateway stays up until the deploy restarts it at the end with the new code and configuration.

While the deploy holds the gateway stopped, the liveness timer is stopped too, with any push under way. If the deploy fails before the timer would start again, it starts anyway, and the next push reports what the failure left; otherwise it starts once everything it reports on is up.

Whether the gateway is running was considered as the signal instead, and rejected. A gateway started again by hand after its credential was removed would never be reseeded, and a gateway that keeps crashing can read as running at the moment it is asked.

## Consequences

- A deploy that needs no repair takes the agent down only for the restart at its end. One that does keeps it down for the install and the repair, not for the rest of the deploy.
- Every deploy asks the release for its status, which takes several seconds on the host while the gateway keeps answering.
- A deploy that keeps the gateway up writes the new code and configuration under it. The gateway takes the configuration in live until the restart at the end, and a tool or job it starts in the few seconds the code is being replaced can fail. On a new release, the old release reads the new release's configuration until the stop.
