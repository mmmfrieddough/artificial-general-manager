# The assembled-context artifact

`emit.py` renders one session's assembled model context as a file and fails
when that context violates an invariant. The host role installs it, and the
deploy runs it there after converging.

The assembled context is the largest thing this system produces and the only
one with no other means of verification: roughly a dozen sources under
different ownership are composed at runtime, and nothing else observes them
together. Four of the ways it goes wrong are silent. A workspace file over the
bootstrap cap is injected short while the file on disk stays whole, so the
source and the injected copy agree with each other and the agent quietly loses
policy or memory. A workspace the runtime cannot find is replaced by a stock one
it writes for itself, which is whole and coherent and none of this product. The
plugin hooks that carry the mechanics core and the strategy fail open, leaving
the turn to complete without them. And a
credential that reaches a prompt is not repairable afterwards.

## What it reads

Everything comes from the records the runtime writes for a turn, under
`OPENCLAW_STATE_DIR`:

| Record | What it supplies |
| --- | --- |
| `agents/<agent>/agent/openclaw-agent.sqlite`, `session_nodes` | the session's id, the runtime's own report of what it injected, and the token budget it planned against |
| the same database, `trajectory_runtime_events` | the compiled system prompt, messages, tool schemas, trigger, the owner's words the trigger was built on, and the provider-reported prompt tokens |

The database is opened read-only and not immutable: the store runs in WAL mode,
and an immutable open ignores the write-ahead log, which is where the turn just
taken still is. A WAL reader does not block the Gateway writing.

The injection report is read from the session row rather than from the
trajectory, which truncates the block carrying it.

The report names each injected workspace file, its length on disk, and the
length of the copy that went into the prompt, so the injected copy is cut out
of the prompt at the length the runtime states rather than at the next heading:
a file's own headings are indistinguishable from the one delimiting it.

## What it asserts

- **The runtime read the workspace the deployment installs, and every bootstrap
  file in it reached the prompt.** Those are the two ways of losing the whole
  contract rather than part of one: a path the runtime cannot use is replaced by
  a stock workspace it seeds itself, and a file it did not find is reported
  rather than complained about. Both leave everything below passing.
- **Injected size equals raw size for every bootstrap file.** Those counts are
  the runtime's own and are recorded whatever the prompt does. Where the prompt
  text is recorded too, the injected copy is also compared against the file on
  disk rather than only against that accounting, and a file rewritten between
  the turn and the comparison reads as a mismatch, which is why the deploy runs
  the two together.
- **Every file the deployment installs is in the assembled workspace.** The
  runtime names only what it injects, so the mechanics modules the agent opens
  on demand are outside every other reading here: a module that did not arrive
  leaves the agent guessing filenames, failing, and answering from the summary
  it holds. This one reads both trees and compares contents.

- **The plugin's system context reached the prompt.** The hook that carries the
  mechanics core and the strategy fails open on a budget of its own, so an
  absent block is the expected silent failure rather than a hypothetical one,
  and the agent then answers fluently and wrongly about a rule it no longer
  holds. The injection report describes the prompt before a plugin prepends to
  it and the compiled record describes it after, so the difference between the
  two is the contribution, and `--plugin-system-chars` is what that is held
  against. The prompt the release records observing itself send is not used:
  the transport strips boundary markers the other two count, which leaves it
  short of the block by a few dozen characters. That number comes from the
  plugin itself, which is the only thing that knows what its hook returns. The
  reading is one figure for every contribution rather than one per block, which
  is what the runtime records; a second contribution therefore goes into the
  number the plugin prints, not into a second argument here, or an absent block
  would pass on the strength of the other one. The turn runs through the
  Gateway, so this also covers the Gateway declining to start the hook at all,
  which it does for a non-bundled plugin not granted conversation access.

- **The current fantasy reference reached the trigger.** Its handler is the
  only thing prepended to the trigger, so the compiled trigger has to be longer
  than the owner's words the runtime records apart from it. Where the reference
  cannot be had the handler leaves a notice in its place, which this reading
  cannot tell from the reference. The recorder redacts text it takes for malformed JSON,
  and a quoted name followed by a colon is enough, so most references leave a
  placeholder in place of the trigger. A placeholder where the owner's words
  alone were recorded whole is taken as the reference having arrived, with its
  length unknown.

- **The measured total sits within the route's prompt budget**, which is the
  budget minus the reserve the runtime applies before compaction. The release
  reports a cached prefix apart from its input tokens, so the total counts both.
- **No credential value or fragment appears in the assembled text**, where
  there is assembled text to search. Values come from environment variables
  named on the command line, and only the names are ever printed or written. A
  value shorter than twelve characters is refused rather than searched for,
  because a short one matches ordinary prose.

The runtime stops recording a string past a size cap of its own and leaves a
marker in its place, carrying the length it replaced. The compiled prompt is
past that cap on every turn, because it carries the plugin's block, so the
bootstrap reading holds on the runtime's counts alone, the credential search
reports as not established rather than as passing, and the artifact carries no
assembled text. A large league's reference takes the trigger past the same cap,
and its marker's count is what the reference reading uses. Searching a prompt
past the cap needs a capture of the request itself
(`docs/archive/openclaw-assembled-context-and-route-budget.md` §2.1).

There is no wake file to account for. The release stopped reading one, so
nothing names it on any turn and the wake's procedure is a skill any turn can
read; `openclaw/config/README.md` carries what carries the wake instead.

Whether the context is coherent is not asserted, and is the reading the
artifact exists to make possible.

## What it is not

The compiled record is the runtime's view at the moment it assembled the
prompt, not the bytes that left the machine. It inserts a cache-boundary
marker, redacts the session id, omits the timestamp prepended to the trigger,
and truncates nested tool schemas, which drops properties that were sent.
Composition, size, and injected content survive that. A claim that a capability
is **absent** does not, and needs a capture of the request itself
(`docs/archive/openclaw-assembled-context-and-route-budget.md` §2.1).

The turn it measures is a probe run from the command line, so the channel
material a delivered conversation adds is not in it.

## Running it

`infra/host/README.md` covers the host that wraps the whole sequence as
`agm-context-probe`, which is what the deploy runs over SSH: it checks that the
installed configuration loads, asks the installed runtime for one turn as the
user the Gateway runs as, sources the host's own secrets, and emits the
artifact under `/var/lib/agm/assembled-context/`.

Any session the runtime has recorded can be rendered instead, so a conversation
that already happened is readable after the fact:

```console
$ python3 /usr/local/lib/agm/emit.py \
    --state-dir /var/lib/openclaw \
    --agent main \
    --session-key agent:main:main \
    --workspace /var/lib/agm/workspace \
    --installed /opt/agm/openclaw/workspace \
    --secret-env TELEGRAM_BOT_TOKEN \
    --plugin-system-chars "$(node /opt/agm/openclaw/plugin/index.mjs)" \
    --output /var/lib/agm/assembled-context/main.md
```

`--installed` is the tree `agm-workspace.service` installs from, which
`systemctl cat agm-workspace.service` names in its `ExecStart`.

It prints the sizes, the component boundaries, and which assertions held, and
writes those plus the assembled text to `--output`. It exits 1 when an
assertion fails and 2 when it could not run one at all.

Artifacts stay on the host, readable only by root: they carry assembled prompt
material, so they are held to what governs a credential rather than to what
governs a log.
