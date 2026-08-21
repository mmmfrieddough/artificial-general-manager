# OpenClaw assembled context and route budget

**Status:** Observation against the pinned release
**Checked:** August 20, 2026
**Related:** `NFR-OBS-013`, `NFR-SEC-013`, `OQ-CONTEXT-06`, `OQ-CONTEXT-07`,
`docs/context-plan.md` §4, `docs/testing-strategy.md` §2.5, ADR 0017, ADR 0018,
`docs/research/openclaw-capability-catalog-and-mcp.md`,
`docs/research/openclaw-context-window-and-compaction.md`,
`docs/research/agent-memory-structures.md`,
`docs/research/openclaw-session-store-compaction.md`

What produces the assembled model context at this pin, how faithful that
artifact is to what was sent, and what the compaction configuration in
`openclaw/config/openclaw.json` actually does. Everything here was observed on
the date above against OpenClaw 2026.7.1 (`2d2ddc4`) from the
`nix develop .#openclaw` shell.

`docs/research/openclaw-capability-catalog-and-mcp.md` established the catalog
and named the trajectory as a candidate assembled-context mechanism. This record
tests that candidate. Two of its claims are corrected here: the trajectory does
not carry tool schemas in full (section 3), and over-budget bootstrap truncation
is not silent (section 4).

## 1. How this was observed

The repository's own `openclaw/config/openclaw.json` was copied to a scratch
path with four changes: the Telegram channel disabled, the MCP server commands
pointed at this worktree's `.venv` entry points, the workspace pointed at a copy
of `openclaw/workspace/`, and a recording provider registered alongside the
`openai` one and selected as `agents.defaults.model`.

`tools.profile`, the allow and deny lists, the plugin allowlist, and
`skipBootstrap` were the deployed file's own in every run below.
`bootstrapMaxChars` was too, and section 4 exceeded it by enlarging the
workspace file rather than by lowering the cap. The `compaction` block is the
subject of sections 7 and 8, so those sections varied it deliberately; each
table there names the values it ran, and where a result depends on a value that
is not the deployed one, it says so.

The recording provider is the instrument. It is a standard-library Python HTTP
server speaking the OpenAI-completions protocol on loopback, which writes every
request body it receives to disk before answering, and streams its reply as SSE.
**That recorded body is the assembled context by construction**: it is what the
runtime put on the wire. Three levers were added to it, each used in one
experiment below: a chosen `prompt_tokens` in the reported usage, a well-formed
compaction summary in place of the canned reply, and the ability to fail or
stall a summarization call.

Every claim was read from that wire record, from the release's own per-session
trajectory, or from both. Where the two disagree, section 3 is the subject.

Both runtime paths were exercised: `openclaw agent --local`, which runs the
embedded runtime in process, and `openclaw agent` against a running
`openclaw gateway run`, which is the deployment's path. The compaction results
in section 8 were reproduced on both and did not differ.

Claims are marked in the `docs/research/README.md` vocabulary. Unmarked claims
are **Observed**.

## 2. The two mechanisms, and what each one is

`OQ-CONTEXT-07` names three candidates in descending fidelity. Two of them exist
at this pin and both were exercised.

**Provider-side capture** is ground truth and needs nothing from OpenClaw. A
stand-in provider is the simplest form and is what most of this record uses, but
it only covers a route you can point at yourself. Section 2.1 records the form
that does not have that limit.

**The debug proxy** is the release's own provider-side capture, and it is the
answer to `OQ-CONTEXT-07`'s mechanism question. Section 2.1.

**The per-session trajectory** is written without being asked, to
`<state>/agents/<agent>/sessions/<session>.trajectory.jsonl`. A single turn
produced seven records:

```text
session.started  trace.metadata  context.compiled  prompt.submitted
model.completed  trace.artifacts  session.ended
```

`context.compiled` is the assembled-context record. Its `data` carries
`systemPrompt`, `prompt`, `messages`, `tools`, `imagesCount`, `streamStrategy`,
`transport`, and `transcriptLeafId`, and the record itself is tagged with
provider, model id, and model API.

### 2.1 The debug proxy captures the bytes, against any route

`openclaw proxy run -- <command>` runs a child command with capture enabled.
`openclaw proxy coverage` reports eleven transports, nine captured and none
uncovered, and the relevant entry is the one every provider goes through:

```json
{
  "id": "provider-transport-fetch",
  "label": "Provider HTTP transport",
  "protocols": ["http", "https", "sse"],
  "status": "captured",
  "notes": "Central provider fetch seam routes through explicit proxy overrides and records request/response payloads."
}
```

A turn run under it logged `proxy=env` on the provider fetch and stored the
exchange in `capture_events` and `capture_blobs` in the state database. The
request blob decompresses to 24,925 bytes, byte-for-byte the request the
stand-in provider recorded, and **the tool schemas are complete**: the `message`
tool carries all 27 properties including `gatewayToken`, `action` carries its
`["send"]` enum, `targets` carries its item schema, and `memory_get` carries
`["memory", "wiki", "all"]`. None of the depth-6 truncation of section 3 is
present.

It also writes its own root CA to `<state>/debug-proxy/certs/root-ca.pem`, so it
terminates TLS rather than requiring the endpoint's cooperation.

**Inferred:** that it therefore captures the live ChatGPT/Codex route, which is
HTTPS through the same `provider-transport-fetch` seam. That follows from the
coverage entry and the CA, and was **not** observed, because no auth profile
exists here to complete a Codex turn. This is the one step needed to close both
the transport gap and the absence-assertion gap, and it is a single run once a
credential is available.

Neither text labels component boundaries as data, and section 5 records the one
marker the prompt itself carries. The runtime does keep that accounting
elsewhere, together with token figures, and section 5.1 is what it holds.

**A turn through the Gateway needs a token.** `openclaw agent` against a running
`openclaw gateway run` refuses with `GatewayCredentialsRequiredError` unless
`gateway.auth` is configured, the device is paired, or `--token` is passed;
setting `OPENCLAW_GATEWAY_TOKEN` on both processes was what made the runs in
section 1 work. `openclaw agent --local` needs none of that, and compiles from
the same configuration and workspace in its own process.

## 3. The trajectory is not the wire

The two records of the same turn were compared byte for byte. They differ in
four ways, and the fourth is the one that matters.

Baseline turn, five tools, this repository's `openclaw/workspace/AGENTS.md`
injected, `skipBootstrap: true`:

| | Wire request | `context.compiled` |
| --- | ---: | ---: |
| System prompt | 20,015 chars | 20,022 chars |
| Tools | 5 | 5 |
| Tool schemas | 4,565 bytes | 4,310 bytes |
| Whole request | 25,232 bytes | not recorded |

**A cache boundary the wire never carried.** The trajectory inserts
`<!-- OPENCLAW_CACHE_BOUNDARY -->\n`, 33 characters, at offset 17,795. Nothing
at that offset reached the provider.

**A redacted session id.** Where the wire carries the session UUID verbatim, the
trajectory writes `<redacted>`. `trace.metadata` applies the same treatment to
paths, recording `sessionFile` as `$OPENCLAW_STATE_DIR/...`.

**A trigger recorded without its prefix.** The trajectory's `prompt` is the bare
user text, `'Say ack.'`. The wire carries
`'[Thu 2026-08-20 00:14 EDT] Say ack.'`. The runtime prepends a normalized
timestamp to the trigger, and the artifact does not show it. On this turn
`messages` was `[]` while the wire carried the system and user messages, so a
first turn's history is not represented in that field at all.

**Tool schemas truncated at depth 6, losing a parameter.** The trajectory
records tools as `{name, description, parameters}` where the wire sends the
OpenAI-completions `{type, function}` envelope. What is not presentational is
that nested schema nodes past depth 6 are replaced:

```json
{"limitDepth": 6, "reason": "trajectory-depth-limit", "truncated": true}
```

That marker stands in for the `corpus` enum of `memory_get` (wire:
`["memory", "wiki", "all"]`), the `corpus` enum of `memory_search` (wire:
`["memory", "wiki", "all", "sessions"]`), and the `action` enum, `targets`
items, and `attachments` items of `message`. And the `message` tool's
`gatewayToken` property, present on the wire as a bare `{"type": "string"}`, **is
absent from the trajectory altogether**.

This corrects `docs/research/openclaw-capability-catalog-and-mcp.md`, which
describes `context.compiled` as carrying the tool schemas in full.

Consequence, and it is a limit on how the artifact may be used. `NFR-SEC-013`
requires prohibited capabilities to be established as absent by inspecting what
the model can see. The trajectory under-reports that surface: it showed four of
five `message` properties and dropped the fifth. It is adequate for composition
and size. It is not adequate for the absence assertion, which needs schemas in
full.

The mechanism that does carry it is section 2.1's debug proxy, which recorded
the same turn with every schema intact. So the answer to `OQ-CONTEXT-07` is two
mechanisms with a division of labor rather than one: the trajectory is the
always-on record, written without being asked, and is what the routine
`NFR-OBS-013` composition artifact should be built from; the debug proxy is the
ground-truth capture, run deliberately, and is what the `NFR-SEC-013` absence
assertion has to use.

### 3.1 Reconciling the system prompt size with the previous record

`docs/research/openclaw-capability-catalog-and-mcp.md` §8 measured 11,604
characters for a ten-tool configuration it also described as project-owned
`AGENTS.md` with `skipBootstrap: true`. This record measures 20,015 for five
tools, and the difference is the injected file rather than a disagreement:
subtracting this repository's 9,811-character operating contract leaves 10,204
characters of platform material, which is the same order as that record's
figure. **Derived:** the earlier measurement used a small stand-in `AGENTS.md`,
not this one.

Two adjustments before either figure is used as a floor. 1,920 characters of the
20,015 are one 160-character scratch workspace path repeated twelve times, which
a deployment with a short workspace path does not pay. And five `[MISSING]`
blocks account for a further 1,900, which a workspace carrying those files
replaces with their contents rather than saves.

### 3.2 What the credential assertion did and did not cover

The gateway token and the recording provider's API key were both searched for in
the full request and neither appears, so no credential value entered the
assembled text on these runs.

That is weaker than the fourth `docs/testing-strategy.md` §2.5 assertion. Every
run here had the Telegram channel disabled, and `TELEGRAM_BOT_TOKEN` is the
deployment's real secret on that path. The previous record found that a
Telegram-delivered turn adds channel context to the system prompt, so the one
configuration where a live token could reach the prompt is the one not
inspected. **Untested** for the deployed channel.

## 4. Over-cap bootstrap truncation is not silent

This is the failure `OQ-CONTEXT-07` names as the reason build-side
reconstruction is insufficient, and the previous record left it **Untested**.

A workspace `AGENTS.md` of 25,735 characters was injected under the deployed
`bootstrapMaxChars: 20000`. The runtime logged the cut before making the call:

```text
[agent/embedded] workspace bootstrap file AGENTS.md is 25734 chars (limit 20000);
truncating in injected context (sessionKey=agent:main:trunc)
```

The assembled context then carried the fact in four separate places. A notice
section addressed to the agent:

```text
## Bootstrap Context Notice
[Bootstrap truncation warning]
Some workspace bootstrap files were truncated before Project Context injection.
Treat Project Context as partial and read the relevant files directly if details seem missing.
```

An inline marker at the cut, `[...truncated, read AGENTS.md for full
content...]`; a `[Policy digest from AGENTS.md]` block the runtime extracts from
the file it just cut and re-injects; and an accounting line naming the exact
split:

```text
…(truncated AGENTS.md: kept 9000+policy 6962+3000 chars of 25734)…
```

All four appear identically in the wire record and in `context.compiled`. So for
this failure the trajectory is sufficient, because at this pin the truncation is
not silent.

**The four announcements are a configurable default, not a property of the
release.** `bootstrapPromptTruncationWarning` defaults to `always` and also
accepts `once` and `off`. `openclaw/config/openclaw.json` does not set it, so the
deployment gets `always`; setting it to `off` would make truncation silent again
and is the single value this whole section depends on. This settles the
disagreement `docs/research/openclaw-capability-catalog-and-mcp.md` §8 left open
between the schema default and `docs/research/agent-memory-structures.md` §5's
account of silent truncation, in favor of the schema, and on observed behavior
rather than on schema presence.

Two consequences for how the condition is asserted.

**Injected is smaller than raw, so the size comparison works.** The kept total is
9,000 + 6,962 + 3,000 = 18,962 characters of a 25,734-character source. The
`docs/testing-strategy.md` §2.5 assertion "injected size equals raw size for
every bootstrap file" therefore fires correctly on this case and needs no
replacement. The notice text is a second, independent signal, and it is the
weaker of the two because it depends on the setting above.

The system prompt as a whole did grow, from 20,015 to 29,657 characters, but that
is against a different and smaller baseline file, not evidence that truncation
adds. Measured against its own source the injected copy shrank.

**Head and tail both survive.** A sentinel on the final line of the source file
was present in the injected copy: the cut takes the middle, keeping 9,000
characters of head, the 6,962-character policy digest, and 3,000 characters of
tail. A test that checks only that the last line arrived would pass while most of
the middle is gone.

`bootstrapTotalMaxChars`, the 60,000-character cap across all injected files, is
a second truncation path and was **not** exercised, so whether it announces
itself the same way is unknown.

The other failure `OQ-CONTEXT-07` names, a current reference that fails to
insert, **cannot be tested yet**: `CTX-CURRENT` has no mechanism at this pin,
which is `OQ-CONTEXT-01`.

## 5. Component boundaries the text already carries

Injected files are delimited in the system prompt by a heading carrying the
absolute path, and a file that is expected and absent is named rather than
skipped:

```text
## <workspace>/AGENTS.md
# Operating contract
...
## <workspace>/SOUL.md
[MISSING] Expected at: <workspace>/SOUL.md
## <workspace>/IDENTITY.md
[MISSING] Expected at: <workspace>/IDENTITY.md
```

That is enough to segment the injected-file region without parsing prose. It
does not segment the platform preamble, the tool listing, the date block, or the
trigger, which are contiguous `##` sections of the same shape.

### 5.1 The runtime keeps its own accounting, and it is per component

A run reports more than its text shows. `openclaw agent --json` returns
`meta.systemPromptReport` and `meta.agentMeta.contextBudgetStatus`, and both are
written without being asked: the report into the trajectory's `trace.metadata`
under `prompting`, and both into the session's entry in
`<state>/agents/<agent>/sessions/sessions.json`.

The report accounts for every injected workspace file by name:

```json
{ "name": "AGENTS.md", "path": "<workspace>/AGENTS.md", "missing": false,
  "rawChars": 9810, "injectedChars": 9810, "truncated": false }
```

Beside that it carries both bootstrap caps, the truncation warning mode with
counts of truncated and near-limit files, the system prompt's length and hash
split into project-context and non-project-context halves, each skill's block
size, and each tool's summary and schema sizes with a property count. The tool
figures are of the whole schema: `propertiesCount` for `message` is 27, the
number the wire carries and not the truncated array of section 3. `source` is
`"run"` on every record seen here, and the type also admits `"estimate"`.

So an injected copy can be cut out of the compiled prompt exactly. The heading
carrying the absolute path starts it and `injectedChars` ends it, which the
file's own `##` headings cannot be used for. Cut that way against this
repository's own workspace file, the copy equals the bytes on disk without the
final newline; enlarged past `bootstrapMaxChars` it does not, and the report
marks the same file truncated at 15,498 of 25,850 characters.

The budget status is section 7's arithmetic reported rather than bisected:

```json
{ "source": "pre-prompt-estimate", "route": "fits", "shouldCompact": false,
  "estimatedPromptTokens": 6042, "contextTokenBudget": 272000,
  "promptBudgetBeforeReserve": 222000, "reserveTokens": 50000,
  "effectiveReserveTokens": 50000, "remainingPromptBudgetTokens": 215958 }
```

It names the effective reserve per run, so the adjustment section 7 left
untested is readable rather than inferred, and it is written before the call
rather than after it.

**Token counts are therefore available, which corrects section 2 as this record
first stated it.** The provider-reported input lands in the trajectory's
`model.completed` usage and in the session entry, and the runtime's own
pre-prompt estimate sits beside it. What neither reports is tokens per
component, so whatever emits an artifact apportions the measured total across
the reported characters.

## 6. The registered route budgets 200,000 tokens, not 272,000

`openclaw models list --json`, against the repository's own provider
registration and with no auth profile present:

```json
{
  "key": "openai/gpt-5.6-sol",
  "name": "gpt-5.6-sol",
  "contextWindow": 200000,
  "local": false,
  "available": false
}
```

The `models.providers.openai.models[]` entry in `openclaw/config/openclaw.json`
declares `id` and `name` and nothing else. With no `contextTokens` on the entry
and none on the provider, the runtime budgets 200,000.

The planning assumption throughout `docs/context-plan.md` and
`docs/research/openclaw-context-window-and-compaction.md` is approximately
272,000 active tokens. As the configuration is written, it is 200,000.

`contextTokens` on the model entry is the lever, and section 7 verifies the
threshold moves with it.

**Not established:** whether an authenticated ChatGPT/Codex route would report a
catalog-supplied window instead. The model reads `available: false` here because
no auth profile exists in this state directory, and creating one needs an
interactive terminal or a pasted token. **Inferred:** that an explicitly declared
`models` array is what the runtime reads, so the authenticated catalog would not
override it; this is consistent with the value appearing without auth, but it was
not tested against the live route.

## 7. Two thresholds, both budget minus reserve

There are two distinct paths into compaction and they use different token
numbers. Both were observed.

**After a completed turn**, against the provider-reported `usage.input`. The
recording provider was made to report a chosen `prompt_tokens` and the threshold
bisected. Each row is a fresh state directory and two turns, the second carrying
the stated reported usage.

| `contextTokens` | `reserveTokens` | Reported input | Compaction |
| ---: | ---: | ---: | --- |
| 200,000 (default) | 50,000 | 149,000 | no |
| 200,000 (default) | 50,000 | 151,000 | yes |
| 200,000 (default) | 20,000 | 175,000 | no |
| 200,000 (default) | 20,000 | 185,000 | yes |
| 272,000 | 50,000 | 221,000 | no |
| 272,000 | 50,000 | 223,000 | yes |

**Derived:** this threshold is `contextTokens − reserveTokens`, the configured
reserve is applied as written, and the runtime takes the provider-reported
`usage.input` at face value for the decision.

Both budget fields on a model entry are ours and both move the threshold.
`contextWindow: 272000` alone moves it to 222,000, as `contextTokens: 272000`
alone does, so the budget falls back to the window when no explicit cap is set.
With both present `contextTokens` wins: `contextWindow: 1050000` beside
`contextTokens: 272000` still compacts at 222,000, bisected either side. That
pair is what `docs/context-plan.md` §4 step 3 asks for, a native window recorded
separately from the effective route budget, and the two fields hold them
one-to-one. Removing the `models` array entirely does not fall back to a plugin
catalog: `openai/gpt-5.6-sol` disappears from `openclaw models list` altogether,
so the entry is the only thing declaring the model.

Note that `openclaw models list` prints `contextWindow`, not the effective
budget, so it does not reflect `contextTokens` and cannot be used to read the
threshold back.

**Before a model call**, against the runtime's own estimate. A precheck reports
its arithmetic in full:

```text
[context-overflow-precheck] route=compact_only estimatedPromptTokens=42160
promptBudgetBeforeReserve=40000 overflowTokens=2160 toolResultReducibleChars=0
reserveTokens=20000 effectiveReserveTokens=20000
```

Same arithmetic, 60,000 minus 20,000, on `estimatedPromptTokens` computed
locally rather than on anything the provider said.

**The configured reserve is not always the effective one.** A run with
`contextTokens: 20000` and `reserveTokens: 3000` reported
`reserveTokens=12000 effectiveReserveTokens=12000` and a budget of 8,000, so the
reserve was raised rather than honored. The schema describes the effective
reserve as capped to preserve usable prompt space. **Untested:** the rule that
produced 12,000, and whether a 50,000 reserve on a 200,000 window is adjusted at
all. The section 8 runs used a reserve the runtime echoed back unchanged, which
is why they are quoted with the effective value.

Consequence for the deployment as configured: 200,000 minus the 50,000 reserve
triggers at 150,000, which is 75% of the budget. `docs/context-plan.md` plans a
trigger at 80 to 85% of 272,000, which would be 222,000.

## 8. Compaction trims correctly, and one fallback can stop it

**This section reached the opposite conclusion first, and the first conclusion
was an instrument artifact.** It is recorded here rather than quietly replaced,
because the artifact is easy to reproduce and the failure it produced looks
alarming.

**What compaction does.** Twelve turns of roughly 10,000 characters each with
substantial assistant replies, `contextTokens: 60000`, `reserveTokens: 20000`
echoed back unchanged, honest usage, `mode: safeguard` as deployed. Every turn
succeeded. The request grew normally to 118,913 characters over seven turns,
then compaction fired and the size stabilized:

| Turn | Messages | Request chars | Growth |
| ---: | ---: | ---: | ---: |
| 7 | 14 | 118,913 | +14,773 |
| 8 | 15 | 120,482 | +1,569 |
| 9 | 15 | 121,753 | +1,271 |
| 12 | 15 | 125,572 | +1,273 |

The message count plateaus and per-turn growth falls by an order of magnitude,
which is compaction bounding the context. The structure of the last request
shows what it kept:

```text
system     20,021 chars
user        6,653 chars   summary covering turns 1-5
user       10,254 chars   turn 6 verbatim
assistant   4,519 chars
...                       turns 7-12 verbatim
```

Turns 1 to 5 were summarized and **removed**; the tail from turn 6 is verbatim.
That is the documented behavior, working.

`docs/research/openclaw-session-store-compaction.md` reaches the same boundary
from the storage side: compaction appends a record carrying a summary and a
`firstKeptEntryId` without rewriting the bytes before it, so the file keeps
every turn while replay sends the summary plus the turns after the boundary.
What that record establishes about the transcript and what this section
measures on the wire are the two halves of one mechanism, and they agree.

**The artifact, and why it mattered.** Every earlier run in this record used a
recording provider whose assistant replies were the 17-character string
`ack REPLYMARK0000`, against user turns of 106 to 20,000 characters. Under that
traffic the runtime logged, on every compaction:

```text
[compaction-safeguard] Compaction safeguard: using session branch messages
after compaction preparation omitted real conversation content.
```

Safeguard judged the prepared set to have lost the conversation and restored
the full branch instead, so nothing was ever trimmed and each post-compaction
request carried the complete history with a summary prepended. Giving the
provider substantial replies and changing nothing else made the line stop firing
and the trimming work.

**Inferred:** that the heuristic keys on assistant content surviving into the
prepared set, which degenerate replies cannot satisfy. The exact rule was not
read.

**What the artifact produced.** With trimming suppressed, a session driven over
its budget could not recover:

```text
estimatedPromptTokens=42160 promptBudgetBeforeReserve=40000 overflowTokens=2160
context overflow detected (attempt 1/3); attempting auto-compaction
auto-compaction succeeded for stub/stub-model; retrying prompt
estimatedPromptTokens=43040 promptBudgetBeforeReserve=40000 overflowTokens=3040
context overflow detected (attempt 2/3); attempting auto-compaction
[compaction-diag] outcome=failed reason=already_compacted_recently
[context-overflow-recovery] exhausted provider overflow recovery;
livenessState=blocked suggestedAction=reset_or_new kind=context_overflow
```

Compaction reported success while the retried prompt grew by 880 tokens, the
second attempt was refused as already-compacted-recently, and the session went
to `livenessState=blocked` and stayed there for every later turn. **The same
`contextTokens` and `reserveTokens` with balanced traffic never blocked.**

So this is a real recovery path with a real dead end at the end of it, reachable
whenever the safeguard fallback suppresses trimming. What is **not** established
is that anything in ordinary operation reaches it: it took an instrument no real
model resembles. It is recorded as a property of the fallback, not as a defect
in compaction.

**Untested:** whether realistic traffic can trigger the fallback by other means,
such as a run of very short assistant replies or tool-heavy turns whose results
dominate the window; whether `mode: default` behaves the same way under balanced
traffic, since only the degenerate case was run against it; and whether
`keepRecentTokens` or `maxHistoryShare` changes any of it. `keepRecentTokens` is
the roughly 20,000-token half of the recent-tail defaults `OQ-CONTEXT-06` asks
about, and it remains unmeasured; only the turn count in section 8.1 was.

**Not established, and load-bearing for anything built on this section:** these
runs used a 60,000-token window because it makes the experiment cheap. The
deployed window is 200,000 or whatever section 6 resolves to, and no session was
driven over a window of that size.


### 8.1 What the summarization call looks like

**The recent tail is three turns.** In an eight-turn session the summarization
call received turns 1 through 5, leaving 6, 7, and 8 out of it, which is
`recentTurnsPreserve: 3` at its documented default.

**It carries no tools.** The call goes out with a 310-character system prompt
beginning `You are a context summarization assistant` and an empty `tools` array,
so it costs nothing in schema.

**Safeguard audits the summary and retries.** When the provider answered with its
canned reply, a second call followed carrying explicit feedback as data:

```text
Previous summary failed quality checks (missing_section:## Decisions,
missing_section:## Open TODOs, missing_section:## Constraints/Rules,
missing_section:## Pending user asks, missing_section:## Exact identifiers,
latest_user_ask_not_reflected).
```

Replacing the reply with a well-formed summary carrying those sections produced
one call rather than two. Both the `/compact` context and the quality feedback
are wrapped in `<untrusted-text>` delimiters in the prompt.

The `docs/context-plan.md` step-3 post-compaction fixed baseline, from the
balanced run in section 8: a 20,021-character system prompt, a 6,653-character
summary standing in for five summarized turns, and the three-turn verbatim tail,
which was roughly 44,000 characters there and scales with turn size rather than
being fixed. So the fixed part of the floor is the system prompt plus the
summary, about 26,700 characters, and section 3.1's adjustments apply to the
first term. That figure comes from one summary produced by a stand-in provider,
so treat its size as illustrative rather than as a budget.

## 9. Compaction failure is recoverable, and messages serialize

Both of these were run on the post-turn threshold path with forced usage, where
turns still complete.

**Failure.** The provider was made to answer summarization calls with a bare 500:

```text
[compaction] Full summarization failed: Summarization failed: 500 stub refuses to summarize
```

The turn that triggered it **completed normally** and returned its reply. The
following turn, with the failure cleared, ran normally against intact history and
no summary block. No manual transcript surgery was involved.

This is failure of the summarization call, which is recoverable. It is not the
exhausted-recovery path of section 8, where compaction succeeds and the prompt is
still too large; that one is not recoverable.

**Serialization.** A summarization call was stalled for 25 seconds and a second
message sent to the same session key 12 seconds in. It neither errored nor
interleaved: the two summarization calls were recorded first, the second
message's turn request after them, and that request carried the completed prior
turn's codeword. Both commands exited zero, the triggering turn first.

## 10. What this does not establish

- **The live subscription catalog.** Section 6 reads the configured
  registration, not an authenticated route, so the `OQ-CONTEXT-06` question of
  what budget the live GPT subscription exposes is unanswered.
- **The deployed transport.** Every wire observation used the
  OpenAI-completions protocol, while `openclaw/config/openclaw.json` declares
  `openai-chatgpt-responses`. Two claims inherit that gap: section 3's treatment
  of the `{type, function}` envelope as presentational, and section 7's finding
  that provider-reported usage drives the post-turn threshold. Section 2.1 is
  the instrument that closes it, and closing it is one proxied Codex turn once a
  credential exists.
- **The current reference.** `CTX-CURRENT` does not exist, so the failed
  insertion half of `OQ-CONTEXT-07` has nothing to test against.
- **`bootstrapTotalMaxChars`** and the effective-reserve rule of section 7.
- **The deployed channel's credential exposure**, per section 3.2.
- **`keepRecentTokens` and `maxHistoryShare`**, per section 8.
- **Compaction over a realistic window.** Section 8's runs used a
  60,000-token window to keep the experiment cheap. Nothing was driven over a
  200,000-token one, so the trimming shown there is verified in shape rather
  than at deployment scale.
- **Whether ordinary traffic can trigger the safeguard fallback.** Section 8
  triggered it with an instrument no real model resembles, and did not
  establish that a real one can.
- **Real tool traffic.** The MCP servers were this repository's own entry
  points, but no turn ever called a tool, so no tool result entered the
  assembled context.

Five tools were compiled rather than the ten the previous record measured, and
the difference is accounted for rather than open: `fantasy-data` is disabled in
`openclaw/config/openclaw.json`, the `espn-fantasy` `toolFilter.include` names
one tool where the earlier throwaway configuration named three, and
`fantasy-tools-mcp` declares no tools by design because `fantasy-engine` holds
no calculation to expose. That is five accounted for, and section 3's
schema-fidelity finding was measured against this catalog rather than the
earlier one.

## 11. Reproducing this

Inside `nix develop .#openclaw`, with `OPENCLAW_CONFIG_PATH` at a copy of
`openclaw/config/openclaw.json` carrying the four changes in section 1 and
`OPENCLAW_STATE_DIR` at a scratch directory. The recording provider has to be
registered under `models.providers` and named in `agents.defaults.model`, or the
run goes to the Codex route and records nothing:

```json
{
  "models": { "providers": { "stub": {
    "baseUrl": "http://127.0.0.1:19180/v1",
    "api": "openai-completions",
    "apiKey": "any-non-empty-string",
    "models": [{ "id": "stub-model", "name": "stub-model" }]
  } } },
  "agents": { "defaults": { "model": "stub/stub-model" } }
}
```

The provider must stream: the runtime sends `stream: true`, and an SSE reply
needs `Connection: close` or the client waits on a body it cannot find the end
of. It must also report `usage`, since section 7's post-turn threshold reads it.

```console
$ openclaw config validate
$ openclaw models list --json
$ openclaw agent --local --agent main --session-key agent:main:x --message "Say ack."
$ openclaw gateway run --port <free port>
$ openclaw agent --agent main --session-key agent:main:x --message "Say ack."
```

The assembled context is then the recorded request body, and
`<state>/agents/<agent>/sessions/<session>.trajectory.jsonl` holds the runtime's
own record of the same turn for comparison.

Each result section needs its own configuration on top of that:

- **Section 4** enlarges the workspace `AGENTS.md` past `bootstrapMaxChars`
  without changing the cap, and puts a sentinel on its last line so the kept
  head and tail can be told apart from the elided middle.
- **Section 7's post-turn table** sets `contextTokens` on the model entry and
  `reserveTokens` under `compaction`, and has the provider report a chosen
  `prompt_tokens` either side of their difference.
- **Section 8** sets `contextTokens: 60000` and `reserveTokens: 20000`, reports
  honest usage, and sends turns of roughly 20,000 characters until the precheck
  fires. Forcing the token count instead does not test it, for the reason that
  section gives.
- **Section 9** has the provider answer summarization calls with a 500 for the
  failure case, and sleep through them for the serialization case.

## 12. Revalidation triggers

- The pinned OpenClaw or `nix-openclaw` version moves, which also moves the
  shape of the section 5.1 records anything reads them by name.
- `models.providers.openai.models[]` gains or loses `contextTokens`, or the
  Codex model id or adapter changes.
- Any value in the `compaction` block changes.
- `bootstrapMaxChars`, `bootstrapTotalMaxChars`, `skipBootstrap`, or
  `bootstrapPromptTruncationWarning` changes, or the workspace gains a file.
  Section 4 depends on the last of those defaulting to `always`.
- The tool profile, allowlist, deny list, or an MCP server's `toolFilter` is
  edited, since section 3's schema-fidelity finding was measured against one
  catalog.
- A current-reference mechanism is built, since section 4's untestable half
  becomes testable then.
- `openclaw proxy coverage` stops reporting `provider-transport-fetch` as
  captured, since section 2.1 rests on that seam.
