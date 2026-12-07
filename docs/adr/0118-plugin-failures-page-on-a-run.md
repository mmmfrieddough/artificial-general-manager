# ADR 0118: A context plugin failure pages on a run of three, from the plugin's own record

**Status:** Accepted; amends ADR 0039
**Date:** December 7, 2026

## Context

The context plugin's handlers fail without trace. The release runs a turn
without a handler that threw, and a reference that could not be built reaches
the agent as a notice telling it to read league state through its tools; the
agent answers as usual either way. The health collector alarmed on the gateway's
log lines for both, paging on a single failure and clearing an hour after the
last one.

On one installation that paged fourteen times between late October and early
December, and every page cleared itself. Each was a turn or a few whose
reference timed out on a slow host. The one-hour window was wrong in both
directions: it held the check failing for an hour after a turn the next one
recovered from, and it went green an hour after a handler that failed on every
turn whenever no turn ran in that hour. Turns follow the owner, the wake, jobs
and events, so an hour without one is ordinary. The log carried failures only,
so nothing could show the next turn working.

ADR 0039 treats false alarms training the owner to dismiss notifications as a
threshold problem before a design one.

## Decision

The plugin records what its handlers do, where the collector reads it: each
reference build's outcome, when it ended, and how long it took against the stop
it was given, and for every other handler how many runs in a row have failed.

A failure on one turn is a degraded turn, not a failing system, and is carried in
the body without paging. The check fails when the last three builds of the
reference were not built, or another handler has failed its last three runs,
and recovers on the next success. Nothing ages out: the alarm is about the
latest runs rather than the latest hour, so a quiet stretch neither clears a
broken handler nor raises one.

The body carries the latest build's age and duration against its stop, and how
many recent turns went without the reference, so a build drifting toward its
stop shows before it costs a turn.

## Consequences

- Over the two days traced on that installation, this would have paged once, for
  eight timeouts in a row, where the window paged six times.
- A handler that breaks on every turn pages only on its third turn, which can be
  hours away in a quiet stretch. The agent works around each of those turns.

## Alternatives rejected

- **A longer window, or a count within one.** It still clears on a clock rather
  than on a success, and still reads silence as recovery.
- **Success lines in the gateway's log.** The collector reads the log's tail and
  the log rotates, so the latest runs can fall out of view during the quiet
  stretch the alarm has to hold through.
- **A second check that notifies without paging.** It is a second registration
  and secret for what the body already shows.
- **The runtime's own store for plugin state.** The pinned release keeps it to
  bundled and trusted plugins and refuses it to one loaded from a local path, as
  this one is.
- **Never paging on the plugin.** A handler broken on every turn is silent: the
  agent answers on without its strategy or its reference, and nothing else
  shows it.
