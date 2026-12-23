# Portable agent configuration

`openclaw.json` is the agent's whole configuration. It includes
`./installation.json`, which is not tracked here and carries the values that
belong to one installation:

```json
{
  "agents": { "defaults": { "workspace": "<absolute path to the assembled workspace>" } },
  "plugins": { "load": { "paths": ["<absolute path to openclaw/plugin>"] } },
  "channels": { "telegram": { "allowFrom": ["<owner telegram user id>"] } },
  "commands": { "ownerAllowFrom": ["telegram:<owner telegram user id>"] }
}
```

The file must sit beside `openclaw.json`, because include paths are confined to
the directory holding the configuration. A missing one is a named startup error.

Whatever brings an installation up writes it every time: the launcher in
`infra/local/`, which also runs the development installation, and the host role
on every deploy. The workspace it names therefore cannot drift from the one that
run just assembled. Each writes the whole file, so an installation value added
by hand does not survive the next run. The repository's `README.md` covers
where the bot token and the owner's id come from off a dedicated host, and
`infra/README.md` covers how the deploy workflow holds them.

The plugin path is here for a plainer reason: `plugins.load.paths` resolves a
relative entry against the working directory, so the entry has to be absolute
and no two installations agree on it. `openclaw/plugin/README.md`
covers what the plugin contributes. Getting this one wrong is loud, since
`plugins.allow` then names a plugin nothing found and the run says so.

The workspace path is here rather than in `openclaw.json` because getting it
wrong is otherwise silent: the runtime falls back to a stock personal-assistant
workspace it seeds itself, and the agent answers normally having never loaded
its operating contract. Every installation assembles that directory rather than
pointing at a checkout, and `infra/host/README.md` covers the path, what goes
into it, and what the deploy asserts about it afterwards. `workspace/` here is
only the half that is read-only to the agent, so it is not one on its own.

The owner arrives this way rather than through first-DM pairing, because this
installation holds its configuration immutable and pairing's approval is a write
to it. `OPENCLAW_NIX_MODE` is what holds it and every installation sets it, so
pairing failing to persist an approval follows from that choice rather than
standing as a reason for it.

The id has to be in hand before anything starts, and pairing cannot supply it:
pairing answers a first message with the sender's own id, but it needs a running
Gateway, and the Gateway does not start until `installation.json` exists, which
is the file the id goes in. The Bot API answers without either. Message the bot
once, then read the sender back from the update it recorded:

```console
curl -s "https://api.telegram.org/bot$TELEGRAM_BOT_TOKEN/getUpdates"
```

A wrong or absent id presents as a bot that does not answer.

The release has no heartbeat setting. Its periodic check is an ordinary
scheduled job that only its interactive setup creates, which no installation
runs. The reconciliation wake is a scheduled job instead, which the section
below covers.

`commands.ownerAllowFrom` names the owner's own Telegram entry, which is why it
is an installation value. It is not a second access control:
`channels.telegram.allowFrom` above is what decides who can reach the agent,
and this entry says which sender is the owner. It is what makes the owner's
messages owner turns. An injection is an owner turn by its connection's scope,
and a turn joins another only when their tool authority matches, so without
this entry an event could not join a turn the owner started. A wildcard names
nobody on this release, owner included.

It is set only in `installation.json`, and `openclaw.json` must not carry the
key at all: an include concatenates arrays rather than replacing them, so a
value here would be added to every installation's own entry rather than
overridden by it.

## Scheduled jobs and the wake

The release's scheduler keeps the agent's jobs, and every one is a command job:
when it comes due, the scheduler runs `fantasy-events-inject` on the host, which
sends the job into the owner's session with the same Gateway `agent` call an
event uses. The command inherits the Gateway's environment, which is where it
finds the token, the owner, and the port. A job or wake that comes due while a
turn is running waits for that turn to end, as an event does.

The agent makes its jobs with the `jobs` tool, which `agm-context` contributes
and `tools.alsoAllow` names. The same plugin keeps the wake in the scheduler,
converging it at every Gateway start, and
`plugins.entries.agm-context.config.wakeEveryHours` is its cadence. The health
collector reads the cadence from there too, so the alarm and the wake cannot
disagree.

The release's own scheduler tool is denied with the rest of
`group:automation`. It cannot make a command job, and an owner turn holding it
could rewrite what an existing one runs.

## How a turn reaches the owner

A turn's final reply is the only thing that reaches the owner. The messaging
tool is denied rather than merely left off the allowlist, because the release
adds it back to some turns.

An owner message on Telegram answers back to Telegram. The events service and
the job injector start their turns through the Gateway's `agent` method, which
answers back to the connection that called it, and that connection has already
closed; an injected turn reaches the owner only because the call names
`channel` and `to` and sets `deliver`.

The Gateway requires a visible reply on any turn it treats as the owner
speaking. When the agent ends such a turn in `NO_REPLY` after calling a tool,
the release runs a finalization with no system prompt and no tools, and sends
what that writes. `inputProvenance` with kind `internal_system` marks an
injection as the system speaking, which makes the reply optional, so a
`NO_REPLY` ending sends nothing. That holds only for a turn on the owner's
channel: one started through `chat.send` runs on the Gateway's own internal
channel, where the release requires a result whatever the provenance, and
writes one itself when the agent declines.

An injection that arrives while a turn is running waits for that turn to end
and then runs as its own. The `agent` method has no way to join a running turn,
and `chat.send`, which has one, would force a reply out of every injection that
meant to stay silent.

A scheduled job's own delivery is `none`, since the turn its command starts
does the talking. What it keeps is a failure alert to the owner: a one-shot
whose command fails is disabled rather than retried, and nothing else would say
so.

The Gateway reaches Telegram over IPv4 on any host that has it. Telegram's Bot
API address over IPv6 drops most new connections, and the loss is inside
Telegram's network rather than the host's. The release keeps the resolver's
order, which puts IPv6 first on a host that has it, and moves to the next
address only after 300 ms. `channels.telegram.network` sets `dnsResultOrder` to
`ipv4first` and turns `autoSelectFamily` off, so the one address tried is IPv4.
With only `autoSelectFamily` off, that one address would be the IPv6 one. The
cost is that an IPv4 outage is no longer bridged over IPv6, a path that would
mostly drop the connection anyway.

## How the conversation reads

These settings control when a reply starts and how it appears in Telegram.

| Setting | Why it moves |
| --- | --- |
| `messages.inbound.byChannel.telegram` | `0` starts processing ordinary text immediately. The default waits 300 ms to group successive messages. Forwards and near-limit text fragments keep their separate grouping rules. |
| `channels.telegram.streaming.mode` | `progress` puts a temporary draft above the answer carrying what the agent says it is about to do and the tools it calls, then deletes it and sends the answer as its own message. `partial` instead streams the answer itself and cannot carry the commentary at all, which is a mode check in the release rather than a setting. Approvals, media, and errors deliver normally under either |
| `channels.telegram.reactionLevel` | the default of `minimal` both permits the agent to react and appends a `## Reactions` section to the system prompt telling it to, which the agent has no tool to act on. `off` clears both |
| `channels.telegram.linkPreview` | a preview card is larger than most of what the agent says, and turning it off also skips entity detection on every outbound message |
| `channels.telegram.richMessages` | `true` sends each reply as a Bot API 10.3 rich message, so headings, collapsible sections, and tables render, and the release tells the agent every turn which markup it supports. Tables keep the release's `block` mode, which becomes a native table here. The release holds rich messages off because some Telegram clients show one as unsupported; the current official apps render them |
| `channels.telegram.errorPolicy` | `once` sends each distinct channel error one time per cooldown, so an outage does not repeat itself into the conversation. The cooldown stays at the release's four hours |

No acknowledgement reaction is set either, and none fires: the default scope
acks only a mention in a group, and `groupPolicy` above admits no group. That
is the one piece of this posture held by a setting chosen for another reason,
and enabling groups would need it stated outright, since a Telegram reaction
persists with nothing to remove it.

The typing indicator is deliberately not set. It keeps its default, which is
already silent on injected turns, and `agents.defaults.typingMode: "never"` is
the lever if the release's stuck-indicator defects appear.

Formatting beyond that is the agent's own. The release's note on every turn
says which markup renders, so `SOUL.md` says nothing about it.

The bot's name, descriptions, and photo are not here and not in `openclaw.json`
at all. They are Telegram account properties that no host configuration
reaches. `tools/telegram-identity/` holds the copy and the run that applies it.

## The command menu

Type `/` in the private chat to see the commands. On a dedicated host, the button beside the message field opens the read-only Dashboard. Deployment sets that button for the owner through Telegram after checking HTTPS. Opening it sends no command to the Gateway. With Telegram credentials, teardown tries to restore the command button if Dashboard still points to that deployment.

`channels.telegram.commands.native` is `false` and `customCommands` carries the
menu instead. The release's own registration admits its entire built-in harness
or nothing, and the harness is most of it: forty-four built-in commands and one
per bundled plugin, none of which an owner has any use for. Custom commands are
the one menu source the native switch does not gate, which is what leaves a menu
to write at all.

They carry a name and a description and nothing else, so tapping one sends that
text as an ordinary message, and a name matching a packaged user-invocable skill
dispatches into it through the text path that `commands.text` leaves on. A name
the context plugin registers as a command is answered by the plugin instead. An
entry naming neither reaches the model as bare text and fails silently, so the
test suite fails when the menu and the skills and commands the owner can run
disagree in either direction.

The descriptions are written for the owner. A skill's own `description` is
routing text addressed to the model, and the release carries no second one, so
registering skills natively puts the model's copy in front of the owner at a
length the menu truncates.

Three edits here look like tightenings and are not. Setting `commands.config`,
`commands.mcp`, `commands.plugins`, `commands.debug`, or `commands.bash` to
`false` removes nothing, because those five are opt-in and already absent, and
they are the only built-ins a flag reaches at all. Setting `commands.text` to
`false` reads as stopping the built-ins running when typed, and stops the menu
dispatching into skills instead, leaving the turn to answer plausibly from the
model. Turning `native` back on restores the whole built-in menu, which is at
least visible on sight.

Hiding is not disabling. Built-in commands still run when typed, and the
release's directives are parsed ahead of them on every message from an
authorized sender and cannot be turned off at all.

## Environment

| Variable | Supplies | Without it |
| --- | --- | --- |
| `OPENCLAW_CONFIG_PATH` | absolute path to `openclaw.json` | the runtime reads its own default configuration, and none of this applies |
| `OPENCLAW_STATE_DIR` | writable directory for sessions, transcripts, and auth profiles | state lands under the invoking user's home directory |
| `OPENCLAW_GATEWAY_TOKEN` | the Gateway auth token | the Gateway has no token to authenticate operator connections with |
| `TELEGRAM_BOT_TOKEN` | the bot token | the Gateway refuses to start and names the variable |

Two installations must not share a bot token. Two long pollers on one token
contend for the same update stream.

These reach the Gateway. They do not reach an MCP child, which is launched with
`HOME`, `LOGNAME`, `PATH`, `SHELL`, and `USER` and nothing else, whatever the
Gateway's own environment holds. A value an adapter needs has to be declared in
that server's `env`, and an installation-specific one arrives through
`installation.json` rather than being written here. The ESPN adapter reads
`AGM_ESPN_PROFILE` for the installation profile and `AGM_ESPN_CREDENTIALS` for
the credential pair, and otherwise looks for `espn-profile.json` and
`espn-credentials.json` in the installation's state directory: `AGM_STATE_DIR`,
or `~/.local/state/agm` where that is unset, which works because `HOME` is one
of the five. An installation off a dedicated host sets `AGM_STATE_DIR` on every
server, so its state and its services' logs stay under its own prefix.

Those two files are what bind the installation to one league, and no ESPN read
or write takes a league, a season, or a team, so nothing else selects one. The
profile carries the binding:

```json
{ "season": 2026, "league_id": 0, "team_id": 0 }
```

and the credential file the pair ESPN authenticates with:

```json
{ "swid": "{…}", "espn_s2": "…" }
```

The pair sits beside the profile rather than in it, because the binding above
is ordinary configuration and the pair is not. Both are read per call rather
than held, so a pair replaced under a running adapter is observed by the next
operation. Neither is placed here by hand in the ordinary case: the owner's
message carrying the cookies writes the pair once ESPN accepts it, and
`espn_set_league` writes the binding once ESPN opens a league the pair holds a
team in. The pair is installed in the Gateway rather than in the adapter, so
the Gateway's environment has to resolve the same credential file the
adapter's does. Replacing the pair leaves the binding alone. Either one
missing or unreadable reports the whole installation as `not_configured`: half
of one is an installation every ESPN read and write refuses, and reporting it
as configured leaves the owner with nothing to supply. The connection tools are
the exception, since supplying the missing half is what they are for.

It also reads `AGM_ESPN_WRITE_MODE`, which decides how far a write may get:
`disabled`, `dry-run` for a write planned and never submitted, or `enabled`. An
absent or unrecognized value is `disabled`. This is one of the
installation-specific values, because two installations need not permit the
same writes. Naming a mode is
necessary and not sufficient: a write tool the server's `toolFilter.include`
omits is never sent to the model at all.

Every server reading ESPN or football data shares one SQLite read cache, found
through `AGM_STATE_DB` or, unset, beside the two files above. Moving it means
moving it on every server: one left on the default keeps a copy of its own and
the rest stop sharing documents with it, which shows up as traffic rather than
as an error. `AGM_OBSERVATIONS_DB` names the file holding the event checkpoints
and when each projection value was first seen, and resolves the same way.

## Pinned rather than chosen

`bootstrapMaxChars` and `bootstrapTotalMaxChars` are set on purpose. They are
live despite `skipBootstrap: true`, which drops the release's starter files
rather than injection itself. A workspace file over either limit is injected
truncated while the file on disk stays whole, so the numbers are held still
rather than allowed to move under the workspace with a release upgrade. Both
repeat the release's defaults.

## Compaction runs after the reply

`compaction.mode` is `safeguard`, which is not the release's default. In
`default` mode the release also compacts inside the turn: after the answer is
written but before it is delivered, so the owner waits for the whole summary,
and under the model idle watchdog, which can abort a slow summary and take the
finished answer with it. `safeguard` switches that off and leaves compaction to
the maintenance the release runs once the reply has been delivered. A message
that arrives while that maintenance is running cancels it, and the session is
compacted before that message is answered instead, so that message waits.
`tools/check-compaction-threshold/` fails if the mode moves back or
`compaction.enabled` turns the maintenance off.

`safeguard` also re-distills the previous summary rather than appending to it,
fits the result to a budget, and audits that its required sections survive,
where `default` accumulates until a hard cut drops whatever comes last.

The summary is written by `gpt-6-luna` rather than the conversation's own
model. On a long-running installation's history `gpt-5.6-luna` compacted in 55
to 62 seconds against `gpt-5.6-sol`'s 73 to 93, and on one test-league history
`gpt-6-luna` took 4.4 seconds where `gpt-5.6-luna` took 4.9. `keepRecentTokens` is 30,000 against the release's 20,000. It is the
recent history kept word for word, tool results included, and the cut falls on
a turn boundary, so a turn larger than the budget keeps nothing: that installation's
older history, whose recent turns carried 60,000-character results, kept no
message at either figure, while a session on the reshaped reads kept its last
six exchanges at 30,000. Raising it raises what each compaction resets to, so
compaction comes sooner.

There is no reserve or trigger to set. The release stopped accepting
`compaction.reserveTokens`, and it compacts at three quarters of the route
budget whatever the reserve, so compaction fires at 204,000 of 272,000. A turn
that crosses that line inside a tool loop compacts before its next model
request rather than after delivery. Declaring a different `contextTokens` is
what would move the trigger, and it is not done here: it buys the number by
making the field stop meaning what it says.

## Old tool results are trimmed

`contextPruning.mode` is `cache-ttl`, which the release leaves off for every
provider but Anthropic's. Once five minutes have passed since the gateway's last
model request, and the history is past about 30% of the route budget, a tool
result over 4,000 characters is sent as its first and last 1,500 with a note
saying so, and past half the budget older results are cleared to a placeholder.
Results behind the third most recent model message are the only ones touched,
and the stored transcript keeps every result whole. The clock lives in the
running process, so the first request after a restart never prunes.

The release prunes only an eligible route. For the `openai` provider the Codex
base URL is eligible; a proxy URL, or the provider entry renamed, switches
pruning off without an error.

## What writes nothing, and what stops it

Nothing this project writes into the prompt names the facilities below. Naming
one to forbid it introduces it, so each is held off by a setting instead, and
there is no second layer behind these entries. The release's own assembled
sections name the dated `memory/` path anyway, and `promptMode`, the setting
that would suppress them, is carried on the per-run agent request rather than
in configuration.

| Facility | What stops it |
| --- | --- |
| The release's starter workspace files | `agents.defaults.skipBootstrap`, above |
| The bundled `session-memory` hook, which writes a dated note under the workspace on `/new` and `/reset` | `hooks.internal.enabled`, which is `false` and takes every bundled hook with it. The section below covers why the switch is global |
| Dreaming | `plugins.slots.memory`, which is `none`, so the memory plugin that dreams does not load |
| The pre-compaction memory flush | `agents.defaults.compaction.memoryFlush`. Its write path is a dated note that no custom prompt redirects, so this is off rather than pointed elsewhere |
| Anything else arriving under a dated path | Nothing writes one once those are off. The catalog holds no tool that can create a file, and the workspace root has to stay writable for the files the agent writes, so what keeps the path empty is the absence of a writer rather than the filesystem |

## No bundled hook runs

`hooks.internal.enabled` is `false`, and the entries map that used to name
`session-memory` is gone with it. The switch decides whether the gateway loads
hook handlers at all, so nothing bundled, managed, or dropped into the
workspace registers, and every hook event then fires against an empty
registry. A plugin that calls the hook SDK's own registration function
bypasses the loader and would still be dispatched; nothing loaded here does.

The entries map is not a second way to say the same thing. It is read only
while `enabled` is unset, and then as a positive allowlist rather than as a set
of exceptions, so a map holding nothing but disabled entries resolves to no
hooks configured. To run exactly one bundled hook, leave `enabled` unset and
name that hook with `enabled: true`; setting `enabled` to `true` admits every
bundled hook the release ships, now and after an upgrade.

`openclaw hooks list` cannot answer this question. It reports per-hook state
and never reads the switch, so it prints every bundled hook as `ready` whether
the switch is false, true, or absent. What answers it is the gateway's own
`[hooks] loaded N internal hook handlers` on startup, printed only when it
loaded at least one, so absence of that line is the posture holding.
`tools/check-agent-catalog` fails when the switch moves.

The repository's own plugin is unaffected. It contributes through the plugin
API's `before_prompt_build`, which is a different registry, and the startup
line naming loaded plugins is what shows it arriving.

## Session retention

`session.maintenance` states four values the release would otherwise supply
itself. Three of them are not the release's defaults, and the fourth is:

`mode` repeats the compiled default of `enforce`, because the release's own
type declarations document that default as `warn`. Which one an unset mode
resolves to is therefore not answerable from the release's surface, and every
other value here does nothing unless enforcement runs.

`pruneAfter` sets how long a session is kept, against a release default of
thirty days. `maxEntries` is raised because the release's cap of 500 evicts
well inside a window this wide at any real rate. Lower either and the window
shortens without saying so.

`maxDiskBytes` is the only bound on the directory's size, since every sweep
that runs anyway expires files by age. It is the transcript half of a budget
whose journal half is the host role's journald cap, `agm_journal_max_use`,
both sized against the one disk they share. Two things about it
are easy to miss: the suffix is binary, so `6gb` is 6,442,450,944 bytes, and
the budget is per agent, so a second agent would claim this much again rather
than share it.

## The runtime is declared, not inferred

`models.providers.openai.agentRuntime.id` names the embedded runtime. Without
it the release infers one, and for the OpenAI provider the inference reads the
base URL: the official OpenAI address resolves to the native Codex runtime, and
the subscription endpoint `openclaw.json` registers is what suppresses it. That
address is chosen for authentication, so leaving the runtime to the inference
lets a change of endpoint decide which runtime is asked for.

Declaring it also decides what happens when the named runtime cannot load. An
inferred one is replaced by the embedded runtime with nothing said; a declared
one refuses the turn and names itself.

An `agentRuntime` under the provider's `models[]` entry, or under
`agents.defaults.models`, outranks this one. Neither exists here, and adding
either overrides the declaration without touching it.

`agents.defaults.thinkingDefault` is declared for the same reason.
Unset, the release resolves the reasoning effort from the model's profile and
the runtime catalog, then clamps it to a level that catalog advertises, so what
the turn is asked to spend depends on what the route publishes on the day. This
route resolved to `low` against the release's own target of `medium`. A declared
value is returned before any of that runs, and `params.thinking` under
`agents.defaults.models` outranks it.

`agents.defaults.utilityModel` is the empty string, which the release reads as
no utility model at all. Unset, it routes side work to the provider's small
model: progress narration in Telegram, session titles, and a recap of each
conversation after every turn, which sends excerpts of it to a second model
nobody chose. Naming none also covers side work a later release adds.

`agents.defaults.models` aliases a smaller model as `dev`, the one the
development installation runs unless asked for another, so a test turn that
does not need the larger model costs a fraction of one that does. The release
reads that map as the only models an override may name unless a
`modelPolicy` is present, so the empty `modelPolicy` beside it keeps every
model open to an installation's owner.

## Changing the capability surface

`tools`, `plugins`, and `mcp.servers` decide what the model can call. Four
edits to them look harmless and are not:

- removing `bundle-mcp` from `tools.alsoAllow` drops every MCP tool, and the
  warning printed for it reads as though the entry were inert;
- denying `group:plugins` takes the MCP tools with it, because configured
  servers surface as plugin-owned tools;
- adding `group:fs` back to `tools.deny` removes `read` and `edit`, leaving the
  agent unable to write any of its own files. Deny beats allow, so the allowlist
  does not save them, and the edit reads as a correction restoring a denial that
  belongs beside the others.
- dropping `jobs` from `tools.alsoAllow` removes the scheduling tool. A
  plugin's tool reaches the catalog only when the allowlist names it, so the
  agent and the wake lose every job with nothing reporting it.

The last two of those are enforced. `tools/check-agent-catalog` covers the
edits whose damage is silent, and the first two announce themselves on the
first request by removing every fantasy operation the agent has, so they live
here as prose instead. Its README carries the rules.

`plugins.allow` is a positive allowlist and names two things. `openai` is the
provider plugin the route needs. `agm-context` is this repository's own, which
puts the mechanics core and the strategy at the head of the system prompt,
carries the scheduling tool and the wake, and is the only plugin here that a `plugins.load.paths` entry has to find. The Telegram
plugin loads because its channel is enabled, so it does not appear there and is
not optional.

Widening that list is a reviewed capability change rather than a configuration
edit, and admitting this one was recorded as a decision.
`openclaw/plugin/README.md` carries what it contributes and the two ways it
stops working quietly.

`plugins.slots.memory` is `none`, so no memory plugin loads, and with it go
`memory_search`, `memory_get`, and the release's trust gate on `USER.md` and
`MEMORY.md`, which withholds them after the writes this agent makes. The
release then injects both whatever their record says, and the deploy asserts
that they arrived (`infra/assembled-context/README.md`). The memory layer the
agent writes is `read` and `edit` over its own files, which are allowlisted
above.

`tools.deny` is mostly there for the edit that widens the profile or the plugin
allowlist without meaning to widen these, since the `minimal` profile admits far
less than the denials exclude. Widening the profile to `coding` was captured to
prove it does that, and the catalog did not move. One entry does bite today:
the release added `gateway` to the `minimal` profile, so denying
`group:automation`, which holds it, is what keeps configuration and self-update
out of the catalog.

Three sets of entries name tools instead of groups, each for its own reason. The
`sessions` group holds `session_status`, which the `minimal` profile carries and
the agent keeps, so denying the group would take that with it; every sibling is
named, because a profile widened to `coding` admitted four of them that only the
profile had been holding out. One sibling bites today: the `minimal` profile
also carries `presence`, which reports who is connected to the Gateway, their
devices, IP addresses, and approximate location. The filesystem group is the
case above, where the group denial cannot be used at all, so `write` and
`apply_patch` are named in its place. And `dir_fetch`, `dir_list`, `file_fetch`,
`file_write`, and `node_inference` belong to bundled plugins rather than to a
core group at all: the file-transfer plugin contributes a filesystem write path
that is not in `group:fs`, so no denial written against the core groups reaches
it.

`tools.codeMode` is `false` because unset now means automatic, and the route's
model is one the release prefers it for. Code Mode hides the whole catalog
behind `exec` and `wait` and reaches every tool by running code the model writes,
so the model stops seeing the tools this section decides on, and every turn
succeeds either way.

`tools.fs.workspaceOnly` is what makes `read` and `edit` a bounded capability
rather than generic filesystem access: it defaults to `false`, and turning it on
refuses any path outside the workspace directory for both.

`agents.defaults.skills` decides which skills reach the model, and it selects
rather than suppresses: the release loads dozens of bundled ones, and only what
this list names is visible. Packaging a skill into the workspace exposes nothing
on its own, and an entry here matching no packaged skill exposes nothing either,
with no error in between. `tests/test_agent_skills.py` catches the second.

Each MCP server also contributes four tools it never declared. A server that
advertises the prompts and resources capabilities surfaces as `prompts_get`,
`prompts_list`, `resources_list`, and `resources_read` beside its own tools, and
the Python SDK advertises both whether or not the server serves anything through
them. So every server carries the same `toolFilter.exclude`, the disabled one
included, and a new adapter needs it from its first commit rather than from the
one that enables it. A server that also names its own tools in `include` gets
the positive allowlist on top; the two keys are independent, and the exclusion
is what stays identical across servers whether or not one has tools yet.

## The route's context budget

The model entry carries the model's definition as well as its budget, because
the pinned release's catalog does not list `gpt-6.3-astra`. `contextTokens` is
272,000, the active budget the runtime plans against, and so what sets the
compaction threshold. The rest is the definition later releases ship for the
model, less the compat flags the release takes only from its catalog. A release
whose own catalog lists the model makes everything but `contextTokens` a
restatement to remove. A turn records the thinking level it ran at in the
session trajectory, which is where to confirm that `thinkingDefault` still
reaches the model.

The model never caches the Responses `instructions` field, so its system prompt
is read from cache only when the release sends it as an input item instead, and
only the release's catalog decides that: a `cachesInstructions` in this entry
does not reach the request. OpenClaw's remote model catalog supplies it, which
the release fetches after it starts, applies within seconds, and keeps for
later starts. Until then, or for six hours after a first fetch that fails,
every model call re-reads the whole system prompt uncached. Without the
definition the release treats the model as one that does not reason and sends
that prompt as a `system` message, which the route refuses with `System
messages are not allowed`, so every turn fails.

**272,000 is the route's own figure for this model.** The subscription route's
model list, which the release reads to build the model, gives `gpt-6.3-astra` a
272,000-token context window.

Verify an edit by reading the tools the provider was actually sent. Which record
depends on what the edit changed. Whether a tool is present or absent is
answerable from the `context.compiled` record of the session trajectory, which
every session writes anyway. Anything about a tool's parameters is not: the
trajectory truncates nested schema nodes past depth 6 and drops properties
below that, so a parameter can be on the wire and missing from it. Use
`openclaw proxy run`, which captures the request bytes, or a run against a local
OpenAI-compatible stub. `openclaw proxy run` needs
`models.providers.openai.request.allowPrivateNetwork: true` added for the run:
the proxy is on loopback, and without that opt-in the transport's own guard
refuses every model fetch with `SsrFBlockedError` before a request leaves the
process. The tracked configuration does not carry it, since it is a debugging
opt-in rather than something a deployed run needs.

Runtime reports are not a substitute either: `tools.effective` projects a warm
MCP catalog it never connects.
