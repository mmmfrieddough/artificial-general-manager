# ADR 0039: External dead-man's-switch liveness monitoring

**Status:** Accepted; narrows `FR-CONV-012`; amends ADR 0029's tick cadence
default; the check's custody and identity amended by ADR 0060, which registers
it from the deploy by name rather than holding its ping URL as a secret  
**Date:** August 15, 2026

## Context

The product deliberately makes silence its normal output. `FR-CONV-010`
suppresses delivery on every turn the owner did not trigger, and `FR-CONV-012`
forbids a still-alive message to compensate. That is correct for the
conversation and it creates one specific gap: **a dead host, a wedged Gateway,
an expired model credential, and a quiet week are indistinguishable to the
owner.** Nothing in the design closes it. `NFR-OBS-003` and architecture §10.3
expect the operator to run `systemctl` and `journalctl`, which answers the
question only when someone thinks to ask it, and the owner is present at
review and configuration rather than on patrol.

Crashes are already handled. `NFR-REL-002` supervises services, systemd
restarts them, and the reboot test in the testing strategy covers recovery. The
uncovered failures are the ones that produce no output at all: host loss,
network loss, a filled disk under the Nix store that `NFR-PERF-001` already
names as the binding constraint, an ESPN credential rotation notice that cannot
be delivered because the delivery path is what broke, and a reconciliation tick
that stops firing.

That last one matters most. ADR 0029 removed `planner-liveness` on the ground
that a declared configuration entry cannot go missing, and then listed as its
own reconsideration trigger the case where "the declared entry proves
insufficient to guarantee execution, for example through a scheduler that
silently drops configured jobs." Nothing inside the deployment can check that,
because any checker is subject to the same failure. The check has to come from
outside.

Two committed decisions determine the only available shape. `FR-CONV-015` uses
outbound Telegram long polling with no webhook, inbound port, TLS certificate,
or public DNS name, and `NFR-SEC-002` binds Gateway to loopback; nothing can
probe the host from outside. ADR 0030 provisions a disposable server matched by
name with no state file, so a rebuild yields a new IPv4 and there is no stable
address to probe even in principle. Monitoring must therefore be **push from
the host, with absence detected elsewhere.**

## Decision

Adopt an external dead man's switch. A **local health collector** on the host
pushes to a hosted check on a fixed cadence; the hosted service alerts the
owner when pings stop arriving or when a ping reports failure.

**Healthchecks.io** is the selected service, tentatively and replaceably. It
provides both halves of what is needed — a dashboard showing last-ping time and
the stored body of recent pings, and absence-plus-failure alerting — on a free
tier, and it is open source, so a self-hosted exit exists if the terms change.
Alerts route to **Telegram and email** together. The Telegram integration uses
the monitoring service's own bot, sharing no fate with the AGM bot token or the
Gateway; email is the independent backup so that one broken integration is not
silence. Neither is the AGM conversation.

The collector runs on a systemd timer at roughly five-minute cadence, which
`FR-SCHED-006` already permits for infrastructure work as distinct from fantasy
monitoring. It reads facts that exist because the system does its job, never by
probing:

- systemd unit state and restart counts;
- disk usage and SQLite size;
- shared canonical state — per-dataset last successful fetch, freshness, source
  health, event cursor positions, and typed ESPN credential health;
- journald error and Telegram polling-watchdog restart patterns.

It pings success when everything is within threshold, and failure with a short
reason when anything is not. The stored body carries the compact live status —
disk, last successful ESPN read, credential state, cursor lag, last agent turn,
last tick — so the dashboard answers "is it alive and working" without the
owner reaching the host.

Three properties are load-bearing.

**The agent knows nothing about any of this.** No health tool enters the
model-visible catalog, `NFR-SEC-013` and `NFR-SEC-014` are untouched, and first-release
acceptance criterion 15 is unchanged. This is not only a smaller surface: a
broken agent is precisely the one that cannot be asked, so self-report was never
the stronger signal. Every fact the collector needs is already written to
systemd, the filesystem, or SQLite as a side effect of ordinary work.

**Health is derived, never synthetic.** "ESPN is healthy" means the last real
read succeeded, not that a prober fired one. A scheduled synthetic probe would
consume the conservative request budget that `NFR-REL-009` and ADR 0023 exist to
protect. The existing private-league credential probe in `NFR-REL-007` stays as
it is — fired on suspicion, not on a schedule.

**The ping follows the work.** A signal emitted before or independently of the
work proves only that the emitter ran.

Detection depth is layered, and the layers are honest about what they cover.
The five-minute collector covers host, network, units, disk, data freshness, and
credentials. The deepest signal — that OpenClaw can complete a turn end to end —
is only proven as often as the reconciliation tick runs, so **the tick cadence
default moves from daily to every six hours**, cutting detection from about 25
hours to about 7. ADR 0029 already names cadence as a configuration value
tunable without redesign and points at raising it as the response to slow
detection; the same change independently shortens the lost-one-shot recovery gap
that ADR 0029 accepts as its main cost. Four cheap phase-guarded runs a day
replace one.

Whether the tick needs its own check depends on evidence not yet in hand. If the
pinned release exposes last-run state where the collector can read it, one check
suffices and `tick overdue` becomes a failure reason like any other. If it does
not, the tick pings a second check with its own period and grace. The
collector-primary design is preferred; `OQ-OPS-05` records the contingency.

A check configured with a period and grace, rather than an expected clock time,
is required. The tick's hour is deliberately arbitrary under ADR 0029 and its
cadence is configuration, so an expected-time check would be a second copy of a
setting nothing keeps in sync — and it would fail silently until it false-alarmed.
Period-and-grace fails in the safe direction: a more frequent tick merely pings
early.

Teardown must retire the check. `NFR-OPS-010` makes teardown available on demand
with no season concept and explicitly anticipates an owner who tears down between
seasons; a switch that outlives its subject pages forever, which is the fastest
way to train someone to ignore the one alert that matters.

Alarm thresholds must not encode a season. Quiet is normal in February, on a bye,
and on most Wednesdays. Alarms fire on *the system failing to work* — stale data,
overdue tick, failing unit, full disk, invalid credentials — never on the league
being quiet. Keying an alarm to fantasy activity would both false-alarm on
schedule and smuggle the calendar assumption `NFR-OPS-010` forbids.

The initial alarm set is disk above threshold, degraded ESPN credential health,
source staleness beyond its dataset's contract, a Gateway unit that is not
active, and an overdue tick. Each names the owner action it implies. An alarm
with no action is deleted rather than tuned.

The ping URL is a bearer token in a URL. It joins the existing deploy secret set
under `NFR-SEC-005` and needs no new custody machinery. Ping bodies reach a third
party, so `NFR-SEC-006` governs them: status facts only, never credential values,
fragments, private chat, or league-identifying detail beyond what the owner
already accepts.

## Consequences

- Host loss, network loss, and total process failure become detectable within
  minutes rather than whenever the owner next asks a question.
- The owner gains a status surface reachable from a phone that survives the
  host it describes.
- A monitoring dependency on a third-party service is accepted. It is the first
  outbound service beyond ESPN, Telegram, OpenAI, and NFL.com. Its own outage
  degrades to the pre-existing situation — no monitoring — rather than to a
  broken assistant, and it can produce a false alarm.
- Because the check is identified by URL rather than by server, rebuilds under
  ADR 0030 need no monitoring reconfiguration. Nothing about the disposable-host
  model is compromised.
- The reconciliation tick runs four times daily instead of once, costing three
  additional cheap phase-guarded turns per day against the model allowance
  `NFR-COST-001` instruments.
- Alerting depends on Telegram-the-service for one of its two channels. The
  dominant failure modes are independent of it, and email is the backup.
- The deepest liveness signal remains bounded by the tick cadence. Between ticks,
  an OpenClaw process that is up but unable to complete a turn is visible only
  through unit state and watchdog restarts. This is accepted rather than solved.

## Reconsideration triggers

Revisit this decision if:

- the selected service's free tier, integrations, or terms stop fitting the use,
  in which case the self-hosted build or an equivalent competitor applies —
  provided it does not land on the monitored host;
- false alarms train the owner to dismiss notifications, which is a threshold and
  grace-window problem before it is a design problem;
- the collector's derived facts prove insufficient to distinguish real failures
  from normal quiet, indicating the underlying state lacks a health contract
  rather than that monitoring needs expanding;
- the deployment stops being a single host, which changes what absence of a ping
  means; or
- operational alerting grows past a handful of conditions, at which point the
  reason each alarm exists should be re-examined before a metrics platform is.

## Alternatives rejected

- **An in-band Telegram heartbeat.** Already rejected by `FR-CONV-012` and
  unchanged here. Routine chatter to prove liveness degrades the conversation and
  trains the owner to ignore it. This ADR narrows that prohibition to what it
  meant — no unsolicited status traffic in the owner's conversation — rather than
  reversing it. Only silence reaches the owner, and it reaches them from a
  different system.
- **Inbound uptime probing.** Requires a listening port, a certificate, and a
  stable name, contradicting `FR-CONV-015`, `NFR-SEC-002`, and ADR 0030. The
  architecture makes this unavailable rather than merely unnecessary.
- **Provider-side monitoring from the hosting console.** It answers the weakest
  question — the VM is powered on — and knows nothing of a wedged Gateway,
  expired cookies, or a stalled tick. It is also configured per server instance,
  so it would need recreating by hand after every teardown, which is exactly the
  memory-dependent upkeep the project refuses.
- **A metrics and alerting stack on the host.** A second system on the same
  single box, needing its own supervision, unable to observe its own host dying,
  and disproportionate under `NFR-REL-001`.
- **A second VPS as watcher.** Doubles the infrastructure surface to relocate the
  same question one level up, where an external service already answers it and
  someone else operates it.
- **A ping from every agent turn.** A dead man's switch needs a promised cadence,
  and agent turns have none: they follow owner messages, events, and scheduled
  jobs, and a quiet day legitimately produces zero. Any window wide enough to
  avoid false alarms would prove nothing. Last-turn time is valuable as dashboard
  information and is carried in the ping body; it is not an alarm.
- **An external `getUpdates` probe against the bot token.** A conflict response
  would indeed prove something else is polling, but it would fight the live poller
  for the update stream, OpenClaw's 120-second watchdog would then restart the
  transport, and the result is a flapping loop that also requires handing the bot
  token to a third party.
- **A model-visible health tool.** Considered and withdrawn. It would add surface
  under ADR 0020 to obtain a weaker signal, since the agent cannot report on the
  failure modes that stop it from answering.
- **Raising the tick cadence far enough to serve as the primary heartbeat.** The
  tick may hardcode an arbitrary hour precisely because it does no time-sensitive
  work. Turning it into a five-minute beacon would let monitoring drive a
  scheduling decision it has no business driving, and the collector already covers
  that cadence without involving the agent.
