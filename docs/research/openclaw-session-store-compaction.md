# OpenClaw session store under compaction

**Status:** Observation against the pinned release
**Checked:** August 20, 2026

**Related:** `NFR-OBS-014`, `OQ-OPENCLAW-04`, `OQ-CONTEXT-04`, `OQ-CONTEXT-07`,
ADR 0017, ADR 0018, `AS-OPENCLAW-04`

Whether compaction rewrites what the release has already written down.
Everything here was observed on the date above against OpenClaw 2026.7.1
(`2d2ddc4`) from the `nix develop .#openclaw` shell.

`docs/research/openclaw-context-window-and-compaction.md` is the design-time
companion: it took the compaction lifecycle from the release's documentation in
July and carries a revalidation procedure whose item 4 asks whether the recent
turns survive verbatim. This record answers a narrower question directly and
does not revalidate the token budgets that record is mostly about.

## 1. How this was observed

A throwaway configuration was pointed at through `OPENCLAW_CONFIG_PATH`, with
state under `OPENCLAW_STATE_DIR` and a loopback Gateway on a non-default port
under token auth. The tool policy was the deployed `minimal` profile and deny
list without its MCP and memory entries, and no MCP server, skill, or channel
was configured, because none of them touch what is measured here.

Two instruments:

- **A stub OpenAI-compatible provider** registered through `models.providers`,
  recording every request body. It answers an ordinary turn with
  `REPLY-<n> acknowledged.` and a summarization request with a fixed sentence
  opening `SUMMARY-MARKER-ZQ9`. It reports `prompt_tokens` as one quarter of
  the serialized message length, so the runtime's budget arithmetic moves with
  the real size of the request rather than sitting at a constant.
- **Numbered nonces.** Every user message carries a `NONCE-nn` that appears
  nowhere else, and the stub's reply and its summary sentence contain none of
  them. Any nonce found on disk afterwards therefore came from stored history
  rather than from something the provider emitted, which is the property the
  whole record rests on.

The discriminator matters here in the way `docs/research/README.md` asks for.
Had compaction rewritten the store, the early nonces would be absent from the
transcript and present only inside a summary; had it appended, they would still
be there with a summary beside them. Those two outcomes differ observably,
which is what makes the nonce sweep a measurement rather than a confirmation.

Turns were driven through `openclaw agent` against the Gateway and, for the
automatic-compaction runs, through `openclaw agent --local` in the embedded
runtime, which is the runtime ADR 0017 selected and the one compaction actually
runs in. Both write the same store.

Every claim is **Observed** against the pinned release unless it says otherwise.

## 2. What the store looks like

One directory per agent, `<state>/agents/main/sessions/`, holding one
`sessions.json` and three files per session, each named by the session id:
`<id>.jsonl`, `<id>.trajectory.jsonl`, and `<id>.trajectory-path.json`.

`<id>.jsonl` is the transcript: one JSON object per line, each carrying `id`
and `parentId`, so the file is a linear chain rather than a list. The first
four records are `session`, `model_change`, `thinking_level_change`, and a
`custom` model snapshot; the rest are `message` records and, once compaction
has run, `compaction` records.

`sessions.json` is the index, keyed by session key, holding the session id, the
absolute transcript path, and the activity timestamps section 5 turns out to
depend on.

## 3. Compaction appends; it does not rewrite

**Observed.** Twenty turns driven into one session produced twelve
`compaction` records, all written by the automatic path (`fromHook: true`), and
not one `message` record was removed. Four further turns took it to sixteen.
The check that settles it is a byte prefix rather than a record count, taken
across those four turns:

```console
before: size=223275 sha=db7774a55c984acc inode=118241930 compactions=12
after:  size=302313                      inode=118241930 compactions=16
prefix sha of first 223275 bytes: db7774a55c984acc
```

Same inode, larger file, and every byte written before those four compactions
unchanged. A rewrite cannot produce that result.

The forced path behaves identically. `openclaw sessions compact <key>` appended
one record and left the preceding 10,298 bytes byte-identical:

```json
{
  "type": "compaction",
  "id": "eb3922a0",
  "parentId": "500f3f77",
  "timestamp": "2026-08-20T05:16:06.007Z",
  "summary": "SUMMARY-MARKER-ZQ9 The conversation covered a sequence of numbered checkpoints. No further detail is retained here.\n\n## Recent turns preserved verbatim\n- User: Checkpoint NONCE-12. Please acknowledge.\n- Assistant: REPLY-013 acknowledged.\n- User: Checkpoint NONCE-13. Please acknowledge.\n- Assistant: REPLY-014 acknowledged.\n- User: Checkpoint NONCE-14. Please acknowledge.\n- Assistant: REPLY-015 acknowledged.",
  "firstKeptEntryId": "d5a57eff",
  "tokensBefore": 110,
  "details": { "readFiles": [], "modifiedFiles": [] },
  "fromHook": true
}
```

**Derived.** `firstKeptEntryId` is a replay boundary, not a deletion. Across
successive automatic compactions in one session it advanced forward through the
chain, `718b2fe0` then `2929ad82` then `0cdcaef1` then `498dcadb`, while the
records it moved past stayed in the file.

The trajectory beside it behaves the same way. Twenty-five turns and seventeen
compactions produced 181 records in `<id>.trajectory.jsonl` carrying every
nonce, with `session.started`, `trace.metadata`, `context.compiled`,
`prompt.submitted`, `model.completed`, `trace.artifacts`, and `session.ended`
once per turn. It is far larger than the transcript, 4.7 MB against 305 KB for
the same session, which matters for section 5 rather than here.

## 4. What the model receives afterwards

**Observed.** The last request the stub recorded in that session held nine
messages: the system prompt, one user message
opening "The conversation history before this point was compacted into the
following summary", and the four turns after the boundary. The transcript at
that moment held all twenty-four.

So compaction reduces the prompt and leaves the record. The `summary` on each
compaction record is not purely model output either: it carries the earlier
model summary plus a `## Recent turns preserved verbatim` section listing the
retained tail in full, and it grew from 2,098 to 13,798 characters over the
sixteen.

**Observed.** Those sixteen compactions cost two provider summarization calls,
and every compaction record carried the `SUMMARY-MARKER-ZQ9` sentence.

**Derived.** The earlier model summary is therefore carried forward and
extended rather than regenerated each time. What decides between the two was
not investigated.

**Observed.** The built-in summarization pipeline is staged: driving one
forced compaction over a fourteen-turn session produced a sequence of provider
requests, the first holding a single message in a
`<conversation>` block, each later one holding the next message plus a
`<previous-summary>` block containing the answer to the request before it. The
system prompt for all of them opens "You are a context summarization
assistant."

## 5. The path that does rewrite, and the one that deletes

**Observed.** `openclaw sessions compact <key> --max-lines <n>` is not
summarization and does not append. It replaces the transcript with its last `n`
lines under a new inode, and names the archive it wrote first:

```json
{
  "ok": true,
  "key": "agent:main:oq04b",
  "compacted": true,
  "archived": "<state>/agents/main/sessions/a76bbcb1-9cf5-4bff-a828-801b4643086f.jsonl.bak.2026-08-20T05-18-24.468Z",
  "kept": 6
}
```

The live file went from 7,598 bytes carrying ten nonces to 2,116 carrying two.
The `.bak` archive is byte-identical to the file before the call. Nothing is
lost, but the loss is moved to an artifact that no longer answers to the
session id, and reaching it is a filesystem step rather than a session command.

**Observed.** Retention, not compaction, is what bounds how much of a season
the store holds. `session.maintenance` defaults to `enforce`, and
`openclaw sessions cleanup --dry-run --json` reports the resolved policy for a
configuration that sets none of it:

```json
{
  "agentId": "main",
  "storePath": "<state>/agents/main/sessions/sessions.json",
  "mode": "enforce",
  "dryRun": true,
  "beforeCount": 5,
  "afterCount": 5,
  "repaired": 0,
  "missing": 0,
  "dmScopeRetired": 0,
  "modelRunPruned": 0,
  "pruned": 0,
  "capped": 0,
  "unreferencedArtifacts": {
    "scannedFiles": 17,
    "removedFiles": 0,
    "freedBytes": 0,
    "olderThanMs": 2592000000
  },
  "diskBudget": null,
  "wouldMutate": false
}
```

**Observed in the release's code.** `DEFAULT_SESSION_PRUNE_AFTER_MS` is
`720 * 60 * 60 * 1e3`, thirty days, and `DEFAULT_SESSION_MAX_ENTRIES` is 500.

**Observed.** Maintenance is not something the CLI has to be asked to do.
Backdating one session's activity timestamps in `sessions.json` by forty days
and then driving an ordinary turn on a *different* session removed the backdated
entry, with no cleanup command run: the store is maintained on save.

What happens to a pruned session's files is worth stating exactly, because the
two artifacts are treated differently:

- the transcript is renamed to `<id>.jsonl.deleted.<timestamp>` and its bytes
  are kept;
- `<id>.trajectory.jsonl` and `<id>.trajectory-path.json` are deleted.

**Observed.** Neither a `.deleted.` nor a `.bak.` artifact is swept afterwards.
Both were backdated forty days and the sweep reported `removedFiles: 0`. The
sweep does remove a bare `<uuid>.jsonl` that no store entry references once it
is older than thirty days: a hand-placed one, backdated the same way, was
reported for removal on the next dry run. A pruned session escapes that only
because the rename takes it out of the pattern.

**Narrowed on August 21, 2026, by
`docs/research/openclaw-session-retention-levers.md` §4.** The `.deleted.` half
of that claim was too general, and the instrument is why. A third pass, whose
counters this command does not report, removes `.deleted.` and `.reset.`
archives by the timestamp inside the filename rather than by modification time,
one age window after the rename that created them. Backdating an mtime cannot
age a stamp that is part of a name, so the sweep above could not have fired.
The `.bak.` half stands: that suffix is in none of the pass's rules, and only a
configured disk budget reaches it.

So under the defaults, a transcript's bytes outlive its store entry by a second
thirty days rather than indefinitely, and the assembled context that produced
them is gone with the entry. An idle session loses its trajectory thirty days
later, and a session in continuous use is never pruned at all, because every
turn refreshes its timestamps.

## 6. What is not a second copy

**Observed.** `<state>/state/openclaw.sqlite` carries no transcript table.
`audit_events` is metadata only, matching what `openclaw audit` advertises: its
rows name the session, the run, and the tool, and hold no message text.
`task_runs` does hold the user prompt in its `task` column, but each row carries
a `cleanup_after` exactly seven days past its creation, which makes it an
operational record rather than an archive.

**Observed.** `openclaw transcripts list` reported "No transcripts found" for a
state directory holding five sessions. That command reads a
separate summary-markdown artifact that nothing in these runs produced, so it
is not a route to session history.

## 7. What this does not cover

- **A real provider.** The stub answers instantly and reports its own token
  counts. Nothing here depends on the reply's content, but the thresholds that
  decide *when* automatic compaction fires were not measured against a real
  route, and `docs/research/openclaw-context-window-and-compaction.md` remains
  the only source for the budget figures.
- **Overflow behaviour.** A deliberately small window drove one session into
  `context_overflow` at the precheck. Turns rejected there left no user message
  in the transcript, and two of twelve rejected turns left an assistant record
  saying the prompt was too large. Whether that is the rule or an artifact of
  a pathological configuration was not established, and the section 3 result
  comes from a run that never overflowed.
- **Session reset.** `session.reset` was not configured, so every run held one
  session per key. Whether the deployment rolls sessions daily decides whether
  the thirty-day prune of section 5 ever has an idle session to act on, and
  that was not tested.
- **Concurrency.** One writer throughout. `session.writeLock` exists and was
  never exercised.
- **Restart.** No Gateway restart was performed mid-session.

## 8. What it means for `OQ-OPENCLAW-04`

The pinned release persists a complete session transcript independently of
compaction. Compaction adds a record and moves a replay boundary; it does not
rewrite the stored session, and the turns preceding the summary are still
present, byte for byte, however many times it runs.

The `NFR-OBS-014` activity record therefore does not need a capture mechanism
built to survive compaction, which was the contingency the question named.
What it does need is a decision about `session.maintenance`, because the
release ships a retention policy that runs in `enforce` mode without being
asked and that deletes the trajectory of any session left idle for thirty days.
That is a configuration choice rather than a finding this record may act on.

## 9. Revalidation triggers

- The pinned OpenClaw or `nix-openclaw` version moves.
- `agents.defaults.compaction` or `agents.defaults.contextTokens` changes.
- `session.maintenance` or `session.reset` is configured.
- The deployment starts creating more than one session per agent.
