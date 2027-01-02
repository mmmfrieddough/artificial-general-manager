# The context plugin

The deployed agent's only plugin, and the only mechanism this release offers for
putting repository-controlled content into a prompt the runtime assembles. The
decision record admitting it says what admitting it cost, since the deployed
capability surface is otherwise kept as small as the product allows.

It contributes one block of system context, which the release places at the
very top of the system prompt under a header naming it plugin-injected rather
than workspace content. Three things are in it: the ESPN mechanics core, the
description of the season model in `knowledge/season-model.md`, and then the
common strategy. It appends the owner's approvals in force and then the
current fantasy reference to the end of the system prompt, and carries the
agent's scheduled jobs, which is the one model-visible
thing here: the `jobs` tool. It also installs the owner's ESPN cookies from
the message carrying them and keeps them out of every stored copy of the
conversation.

## Dashboard buttons

When the Gateway has `AGM_DASHBOARD_IPV4` and an owner, the plugin tells the agent which pages it can offer on Telegram. The plugin reads the instructions from `knowledge/dashboard.md` on each of those turns and appends the list of pages. Each entry in `dashboard.mjs` defines a path segment, a page name, and when the page is useful. The host supplies the same address it uses for the persistent menu button.

The agent can name a single page in the last line of an answer, for example, “The Matchup page shows both lineups.” A specific destination follows the name in parentheses, as in “Matchup page (week 14, team 2).” The page and the plugin use the same field validation and route builder. The plugin remembers the final answer for the owner's private Telegram chat. When OpenClaw reports successful delivery of that text in the same session, the plugin adds a Mini App button to that message with `editMessageReplyMarkup`. The reply supplies no URL or callback data. Opening the page uses the dashboard's normal launch authentication without sending anything back to the agent.

Registering either outbound rewrite hook disables commentary and tool previews even on turns without a button. Editing the keyboard after delivery keeps those previews and leaves the answer readable if the edit fails. The delivery event omits existing keyboards, so the plugin depends on the agent's text answers being separate from interactive prompts.

## The reference it appends

A `before_prompt_build` handler returns the reference as system context, which
the release appends after the approvals. For an owner's message it is the latest
rendering, read from `reference.txt` in the installation's state directory,
which `fantasy-reference-service` replaces after each of the recorder's polls
and each write the agent makes. It is never in a message, so neither the transcript nor
compaction sees it. The handler runs once per turn rather than per model call,
which is what keeps the reference one snapshot across tool calls; the next turn
gets another.

An event's turn and a scheduled job's render their own instead. Nobody is
waiting on either, and an event's has to show the event, which the file may
still be a moment behind. The release says which turns these are, in the
provenance the injection carries.

Its place is set by the provider's prompt cache, which is read back only to the
end of an earlier request the new one begins with whole. A reference that left
its message once the turn ended changed every earlier request, so each turn
start re-sent the whole history. At the end of the system prompt an unchanged
reference leaves every earlier request intact, which is why it names days
rather than minutes.

It is a handler of its own because the release times handlers out separately
and drops only the one that overran. To render in the turn, the handler runs
`fantasy-reference` and the turn waits for what it prints. An owner's message
does the same where the file is missing, over ten minutes old, or older than the
league or login installed, with a Gateway log line saying so. For that the handler asks the release for thirty seconds
rather than its default fifteen, as headroom for a small host, and stops a
render a second short of the thirty. A render that is stopped or fails leaves a
notice in place of the reference, telling the agent to read league state with
its tools, and a Gateway log line naming why. A render past fifteen seconds
holds its turn that long, and the release waits only fifteen for an aborted run
to stop, so an owner's `/compact` sent meanwhile is refused and has to be sent
again.

The block arrives with system-prompt authority, so the fence the renderer
writes around it is the only thing marking it as data. The release's own
runtime-context delimiters delete what they wrap rather than marking it.

## The strategy it carries

`knowledge/strategy.md` reaches the agent exactly as it is written, which is why
it is authored in the second person and carries no identifiers. It closes the
block, so the guidance sits next to the operating contract the runtime injects
below rather than behind the mechanics it is applied to. It is whole because the
whole of it is what the agent needs without a retrieval step: there is no
core-and-detail split here and no file to open.

## The two halves it cuts

`mechanics.mjs` reads `knowledge/espn-mechanics/` and produces both:

```console
$ node openclaw/plugin/mechanics.mjs                        # the core, as a turn gets it
$ just mechanics                                            # the modules the workspace installs
15 modules written to openclaw/workspace/mechanics
```

The **core** is each module's authored `## Core mechanics` section and nothing
below it, assembled per turn, which takes well under a millisecond. The
**modules** are the whole of each one, committed under
`openclaw/workspace/mechanics/` so the workspace tree stays literally what the
deployment installs, and read by the agent on demand.

Both lose the frontmatter, the `## Evidence and unknowns` section and every
claim marker, its evidence state included, because those are the maintainer's
record and the agent acts on the rules. Both gain the module id on the title,
because sentences cross-refer by one and it is otherwise only in the
frontmatter just dropped.

Beyond that label the build cuts whole spans and rewrites no sentence, which is
what makes the result trustworthy without anyone reading it.

## Three ways it stops working quietly

**The manifest decides whether the Gateway runs the hook at all.** Without
`activation.onCapabilities` naming `hook`, the plugin still reports as enabled,
a local run still carries the block, and every Gateway turn omits it. Nothing
observable from a local run catches that, so `tests/test_mechanics_handbook.py`
holds the declaration instead.

**The hook fails open.** A contribution that throws or overruns the release's
default budget leaves the turn completing normally with one Gateway log line
behind it, `[hooks] before_prompt_build handler from agm-context failed`. The
reference handler does not fail open: a `fantasy-reference` that fails or is
missing from the Gateway's PATH leaves the notice instead, logged as
`agm-context: no current fantasy reference this turn`. `outcomes.mjs` records
every build, with its outcome and how long it took, and how many runs in a row
each other handler has failed, under the runtime's state directory, and the
health collector alarms on a run of failures from there
(`infra/health/README.md`). The deploy's context probe checks only that the
plugin added to the system prompt at all, which is what a Gateway that never
starts the hooks fails (`infra/assembled-context/README.md`).

**The agent reaches a module only by name.** It cannot list a directory, so the
list in the deployed operating contract is its whole route. Given a name that is
not there it guesses, fails, and answers from the core without saying it failed,
which reads as verified. Two tests hold that: the contract's list against the
installed directory, and the installed directory against the canonical source.
`just mechanics` is what repairs the second.

## The approvals it appends

`approvals.mjs` reads `APPROVALS.md`, which the agent writes, from the
workspace the turn runs in. The release injects only its own bootstrap file
names, so a third agent-written file reaches a prompt only this way. Each `## `
section is an entry, and one is left out once its `expires:` instant has
passed, or when that line is missing or not an instant with an offset or
`never`. It is read every turn, so an entry leaves the prompt the turn after it
expires without a restart.

## The jobs it keeps

`jobs.mjs` holds the `jobs` tool and the reconciliation wake. Both live in the
release's own scheduler as command jobs that run `fantasy-events-inject`, and
`openclaw/config/README.md` covers how such a job reaches the owner.

The release hands its scheduler only to a plugin service, and builds a turn's
tools from another load of this module than the one whose service it started.
The handle is therefore kept on the process rather than in the module, and a
tool holding it in a closure reports a scheduler that is not running. The wake
is converged when the scheduler reports itself reconciled, at every Gateway
start, so a changed cadence or message reaches the job on the next restart.

## The cookies it keeps out of the conversation

A `before_dispatch` handler looks at each inbound message before its turn runs.
Where one carries something shaped like `espn_s2`, it hands the pair to
`espn-set-credentials` on standard input, which runs the adapter's own staging
and checks and prints the outcome without either value. It never claims the
message, so the turn goes ahead.

A `before_prompt_build` handler tells the turn that outcome, since the turn is
sent the owner's words as typed. A `before_message_write` handler replaces the
value with the same outcome in the text of every message before it is written,
so the transcript never holds it. The handlers run on different loads of the
module, so the outcome passes between them on the process, keyed by a digest of
the value.

Only text is rewritten. Provider signatures sit outside text blocks, and a long
base64 match would corrupt them.

## Where it is installed from

Its path is an installation value in `installation.json`, beside the workspace
path and for the same kind of reason, which `openclaw/config/README.md` carries.
`plugins.allow` in `openclaw.json` names the plugin id and is portable.

The plugin itself is never in the workspace: it arrives in the prompt, and on
disk it sits only where the Gateway runs. It also ships without dependencies,
because the deploy copies the repository and excludes `node_modules`, and
nothing installs any here.

The Gateway does not run the files it finds there. It copies the plugin's own
directory aside and runs the copy, which holds nothing from `knowledge/`, so a
path worked out from the module's own location reads nothing on a Gateway turn
while a checkout still reads everything. The hook finds
the repository from the directory the Gateway says it loaded the plugin from
instead.
