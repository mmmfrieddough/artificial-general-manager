# ADR 0060: The liveness check is registered by the deploy

**Status:** Accepted; amends ADR 0039's custody of the ping URL and the
check's identity  
**Date:** September 6, 2026
**Relates to:** ADR 0030 (name-matched provisioning), ADR 0031 (externally
held secrets)

## Context

ADR 0039 chose an external dead man's switch and placed the check's ping URL
in the deploy secret set, so that a rebuild would inherit the check without
reconfiguration. Shipping the collector showed what that leaves to hand: the
check is created in the service's console, its period and grace are typed
there to match a timer cadence held in the repository, the URL is copied into
a secret, and after a teardown retires the check the secret names one that no
longer exists, so the next deploy needs the whole sequence again. Each step is
upkeep nothing schedules, which is what ADR 0030 refused for the provider's
resources when it matched them by name instead of keeping a state file.

## Decision

The deploy registers the check itself, through the service's management API,
matched by the installation's name, which is the name the server and the
firewall already carry, and converged on every run: its period is the
collector's timer cadence, its grace comes from the same defaults, and every
integration the project holds is attached. Only the ping URL the registration
answers with is delivered to the host. Teardown retires the check by the same
name after the host is gone, and refuses to destroy anything while the key in
hand cannot list the project's checks. The deploy secret set therefore holds
the project's read-write key and no ping URL.

The API's address is a configuration value, so the self-hosted build ADR 0039
names as its exit needs no design change.

## Consequences

- A deploy needs the management key present and read-write. The run refuses
  before the server exists without one, and before the host changes when the
  service refuses it.
- The host never holds the key, and the deployment system never keeps the
  URL. One fewer value has to be rotated after a teardown.
- Renaming the installation orphans its check exactly as it orphans the server
  and the firewall, and for the same reason.
- Alert channels are configured once, on the project, and reach the check on
  the next deploy rather than on someone remembering to attach them.
- The check's period and the timer's cadence are one value, so they cannot
  drift apart.

## Alternatives rejected

- **A hand-created check with its URL held as a secret**, as ADR 0039 wrote
  it. The upkeep above, and a period and grace held in two places that nothing
  keeps in step.
- **Registering from the workflow's shell** rather than from the playbook. The
  period and grace would then live apart from the timer they have to match.
- **Registering from the host.** That puts a key which can delete every check
  in the project onto the machine being monitored.
