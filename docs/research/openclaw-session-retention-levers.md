# OpenClaw session retention levers

**Status:** Observation against the pinned release
**Checked:** August 21, 2026

**Related:** `NFR-OBS-014`, `NFR-OBS-013`, ADR 0050,
`docs/research/openclaw-session-store-compaction.md`

What the pinned release's session-store retention policy accepts, what those
settings resolve to, and which of them reaches the artifacts a prune leaves
behind. The companion record established that retention rather than compaction
is what bounds the store and that its defaults run unasked; this one measures
the levers before any of them is pinned. Everything here was observed on the
date above against OpenClaw 2026.7.1 (`2d2ddc4`) from the
`nix develop .#openclaw` shell.

## 1. How this was observed

Two instruments, both cheap and neither needing a provider:

- **A throwaway configuration and state directory** pointed at through
  `OPENCLAW_CONFIG_PATH` and `OPENCLAW_STATE_DIR`, read back with
  `openclaw sessions cleanup --dry-run --json`. The command reports the
  resolved policy rather than the configured one, so a key that is misspelled,
  deprecated, or ignored shows up as the default it failed to displace.
- **The release's own shipped bundle**, read directly, and its maintenance
  functions called from a script where the command line does not expose them.
  The type declarations ship beside the compiled code, which is what makes the
  section 3 disagreement visible at all.

The discriminator for section 4 is worth stating in advance, because the
companion record's reading of the same behaviour was too general and this is
where the difference lies. Two archives written in the same second, differing
only in the timestamp inside their names, separate a sweep that reads the name
from one that reads the file. Backdating a modification time cannot make that
distinction, and one sweep here answers only to the name.

Every claim is **Observed** against the pinned release unless it says
otherwise. Nothing here was run on the deployed host, and every measurement is
from darwin.

## 2. What the policy accepts, and what it resolves to

**Observed.** The maintenance policy takes a mode, an age window, an entry
cap, an archive-retention window, and a per-agent disk budget with a
high-water target. Configuring the four the deployment pins and reading the
policy back:

```json
{
  "mode": "enforce",
  "unreferencedArtifacts": { "olderThanMs": 34560000000 },
  "diskBudget": {
    "maxBytes": 6442450944,
    "highWaterBytes": 5153960755,
    "overBudget": false
  }
}
```

Three things follow from those numbers. `400d` resolves to exactly 400 days,
so the duration string is parsed rather than rounded to a coarser unit. `6gb`
resolves to 6,442,450,944 bytes, which is binary rather than decimal, so the
suffix means what a filesystem means by it. And the high-water target defaults
to 80% of the budget without being set.

**Observed.** The disk budget is absent unless configured: the same command
against a configuration setting none of it reports `"diskBudget": null`, which
is what the companion record captured. A null budget is not a large one. It is
no bound at all, and section 4 is why that matters more than it sounds.

## 3. The enforced default disagrees with the shipped documentation

**Observed.** The compiled default is `enforce`:

```js
DEFAULT_SESSION_MAINTENANCE_MODE = "enforce"
```

**Observed.** The type declaration shipped in the same package documents the
opposite, on the field itself:

```ts
/** Whether to enforce maintenance or warn only. Default: "warn". */
mode?: SessionMaintenanceMode;
```

The code is what runs, and the companion record observed enforcement acting on
a store that configured nothing. The disagreement is the finding: the release's
own answer to "what happens if this is left unset" depends on which half of the
release is asked, so an unset mode is not a known quantity even before a
version moves it.

## 4. Three sweeps reach three different sets of files

The companion record established that pruning renames a transcript to
`<id>.jsonl.deleted.<timestamp>` and keeps its bytes, and that a sweep
afterwards reported removing nothing. That reading was too general. Enforced
maintenance runs three passes with three different notions of what is
removable, and only one of them appears in the cleanup command's own report.

**Observed in the release's code.** The pass whose counters the command
reports as `unreferencedArtifacts` removes a file only if it is a live
transcript, a trajectory artifact, or a compaction checkpoint that no store
entry references. The `.deleted.` rename takes the file out of the
live-transcript pattern, so it matches none of the three and is skipped
whatever its age.

**Observed.** Against a store holding one 2,000,000-byte `.deleted.` archive
and nothing else, with a budget set below it, that pass and the budget pass
disagree in the same run:

```json
{
  "unreferencedArtifacts": { "scannedFiles": 2, "removedFiles": 0 },
  "diskBudget": {
    "totalBytesBefore": 2000002,
    "totalBytesAfter": 2,
    "removedFiles": 1,
    "freedBytes": 2000000,
    "overBudget": true
  }
}
```

**Observed.** A third pass removes archives by age, and it is the one the
report has no counter for. Calling it directly against a directory holding two
`.deleted.` archives, both written moments earlier and differing only in the
timestamp inside their names, with a thirty-day rule:

```json
{"removed": 1, "scanned": 2}
```

The January archive went and the August one stayed. Both had a current
modification time, so the pass reads the timestamp in the filename and nothing
else. That is why the companion record's sweep reported nothing: backdating a
file's mtime cannot age a stamp that is part of its name.

**Observed in the release's code.** That pass is given two rules, and the two
are not configured the same way. `.deleted.` archives are always ruled on the
age window, and `.reset.` archives on the archive-retention window, which
defaults to the age window and can be switched off. `.bak.` archives, which
the explicit compaction command writes, are in neither rule.

So the three passes reach:

| Pass | Reaches | Keyed on |
|---|---|---|
| Unreferenced artifacts | live transcripts, trajectories, and checkpoints no entry references | modification time |
| Archived transcripts | `.deleted.` and `.reset.` archives | the timestamp in the filename |
| Disk budget | all of the above plus `.bak.`, oldest first, until the target is met | size, then modification time |

Two consequences. A pruned transcript's bytes survive a second full age window
after the prune that renamed them, since the archive's clock starts at the
rename, so the store's bytes span roughly twice the window its entries do. And
the budget is the only bound on how much accumulates inside that span, since
both of the other passes bound age and neither bounds size.

**Observed in the release's code.** The budget frees in three stages, each
stopping as soon as the high-water target is met: unreferenced prompt blobs
first, then removable files oldest-first by modification time, then whole store
entries oldest-first by last activity, skipping the active session. So archives
and orphans are spent before any live session is, and the session in use is
never taken.

## 5. The trajectory is a rolling window, not a per-turn archive

**Observed in the release's code.** The trajectory file is not appended to
indefinitely. Each flush reads the existing file, merges the new lines, sorts,
trims the result to a byte ceiling, and replaces the file. The embedded runtime
passes no ceiling of its own, so the default applies:

```js
const maxRuntimeFileBytes = Math.max(1, Math.floor(params.maxRuntimeFileBytes ?? 10485760));
```

Ten binary megabytes per session, with the oldest events dropped to stay under
it. A single event over 256 KB is truncated in place, preserving its usage and
prompt-cache fields, and the whole file is additionally capped at 50 MB by the
append path.

Two consequences, both **Derived** from that ceiling and the companion
record's measurement of 4.7 MB across 25 turns. A session reaches the window at
roughly fifty turns of that size, after which its earliest assembled-context
records are gone while the session is still live and long before retention
could act on it. And a session's trajectory cannot cost more than ten megabytes
however long it runs, which is what makes the store's growth estimable per
session rather than per turn.

**Observed in the release's code.** Trajectory recording is switched by an
environment variable and is on unless it is set to a false value. There is no
configuration key for it.

## 6. What this does not cover

- **A real deployment's volume.** Every figure here is a ceiling or a
  resolution, not a rate. Nothing has measured what a season of real turns
  writes, and the structured service logs that are the record's other half are
  not written yet.
- **Enforcement on save.** The companion record observed maintenance running
  inside the save path under the defaults. That it also runs there with a disk
  budget configured is **Inferred** from the same code path holding both, not
  separately observed.
- **The entry cap.** `maxEntries` was accepted at 2000 and never exercised,
  because no store here held enough entries to cap. Reading the release around
  it: the cap and the fixed twenty-four-hour prune of gateway model-run
  sessions are both batched behind a threshold ten percent above the cap, so
  raising the cap defers both, while the age prune runs on every save
  regardless. Nothing here creates a model-run session.
- **The deployed filesystem.** Byte accounting was read from stat on darwin.
  Block-level overhead on the host's ext4 root is not in any figure here.
