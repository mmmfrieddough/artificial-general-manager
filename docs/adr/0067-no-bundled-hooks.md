# ADR 0067: No bundled hook runs, and the switch that says so is the global one

**Status:** Accepted
**Date:** September 7, 2026
**Evidence:** measured against the pinned release while answering issue #255

## Context

Five hooks ship bundled at this pin: `boot-md`, `bootstrap-extra-files`,
`command-logger`, `compaction-notifier`, and `session-memory`. ADR 0019 put the
last of them out of the workspace and asked for a supported setting where the
release offered one, and the configuration answered with a
`hooks.internal.entries` map naming it disabled. The other four were understood
to be inherited, running because nothing had said otherwise, and issue #255 was
opened to decide whether to keep them.

**Nothing was inherited.** The gateway loads hook handlers only when the
configuration is read as having any, and it reads the entries map as a positive
allowlist rather than as a set of exceptions. That reading applies exactly when
`hooks.internal.enabled` is unset, which is the shape the configuration had. A
map holding nothing but disabled entries therefore resolves to no hooks
configured, and the gateway loaded none of the five. The four were never
running.

**`openclaw hooks list` cannot see this.** It answers a per-hook question and
never reads the global switch, so it reported four hooks `ready` under the old
configuration and reports all five `ready` with the switch set to false. It is
the surface the wrong premise came from. What the gateway prints on startup is
`loaded N internal hook handlers`, and only when `N` is above zero.

So the choice is between a posture that already holds by accident and the same
posture declared, and the four hooks are judged on their merits either way.
None is wanted:

- `compaction-notifier` sends two strings into the owner's chat when a session
  compacts, in the agent's voice, narrating mechanism the product does not
  narrate. ADR 0032 rejected mid-turn progress narration for leaving permanent
  chat residue, and ADR 0055 rejected the release's own compaction notice for
  adding messages to a deliberately quiet surface. This is that message by
  another route: it is delivered on the runtime's channel reply path rather
  than through the messaging tool, so neither the operating contract nor
  anything else in the workspace reaches it. The upstream argument for it is
  that a compaction pause otherwise reads as a stall, which ADR 0055 already
  answered by moving compaction off the inbound boundary.
- `boot-md` runs a workspace `BOOT.md` as an agent turn at gateway startup.
  There is no such file, so it does nothing today, and what it offers is a
  second instruction surface into a session nobody asked for.
- `bootstrap-extra-files` injects workspace files into Project Context under the
  pinned bootstrap caps. ADR 0064 chose the repository's own plugin for the one
  thing this would carry, and `OQ-CONTEXT-03` recorded why: the bootstrap route
  accepts only the release's recognized basenames, which would force the
  mechanics handbook to ship as `TOOLS.md` against `FR-SKILL-012`.
- `command-logger` appends a JSON line per command to an unrotated file. Its own
  documentation names `~/.openclaw/logs`, which is where it lands only when no
  state directory is set; this installation sets one, so the file would sit on
  the disk ADR 0050 budgets, outside the sweep that enforces that budget. It
  also logs less than it claims: only session resets and stops reach it.

## Decision

The deployment keeps no bundled hook, and `hooks.internal.enabled` is `false`.

That switch decides whether the gateway loads hook handlers at all, so every
hook event fires against an empty registry. The entries map goes with it,
because under the global switch it decides nothing.

Enablement is asserted rather than inherited. `tools/check-agent-catalog` fails
when the switch is not false, which is the only reading available from the
configuration file, since the command-line surface reports the opposite.

Turning a bundled hook on later is a capability decision of the same kind as
admitting a plugin. Nothing about the switch enforces that on its own: setting
it to `true` is one line and admits every bundled hook the release ships. The
check is what makes the edit visible.

## Consequences

- A release that adds a bundled hook, or changes what one does, changes nothing
  here. That was the open half of issue #255 and it is what the global switch
  buys.
- The lever is coarse. It also holds off a hook dropped into the workspace or
  contributed as a plugin's own hook directory, neither of which exists here.
  What it does not reach is a plugin that registers a handler through the hook
  SDK directly, since that bypasses the loader the switch gates; admitting a
  plugin is already a reviewed decision, and this is one more thing that review
  covers. The repository's own plugin is unaffected either way: it contributes
  through the plugin API's `before_prompt_build`, which is a different
  registry.
- `openclaw hooks list` stays misleading about this deployment, and the
  configuration README says so beside the switch.
- Compaction remains unannounced. An owner who sends a message during one waits
  without being told why, which ADR 0055 accepted when it moved compaction to
  the post-turn boundary, where a turn holding a pending reply is the
  uncommon case rather than every case.

## Alternatives rejected

- Leaving the entries map as the mechanism, which is what issue #34 recorded as
  in force. It works only while every entry in it is disabled, and the next
  enabled entry beside it changes what the map means.
- Naming all five hooks disabled individually. Five lines that decide nothing
  the switch does not, each of which goes stale when the release renames a hook
  or adds one.
- Keeping `compaction-notifier` for the stall it covers upstream, and keeping
  `command-logger` for the audit trail. The first contradicts two records; the
  second would record resets and stops, which is not an audit trail of anything
  this deployment does.
