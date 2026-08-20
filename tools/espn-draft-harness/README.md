# ESPN draft harness

Two tools that share a protocol implementation:

- **A simulator** (`src/sim.js`) — a local stand-in for ESPN's draft server,
  socket and REST. Exists so agent code can be built and exercised without
  scheduling a real draft, recruiting four owners, and getting one attempt.
- **A research harness** (`src/run.js`) — drives a real draft end to end while
  running an experiment battery, and produces a report. This is what produced
  the August 2 results in `docs/research/espn-draft-api.md`.

Everything both tools claim about ESPN is cited to a section of that document,
or of `docs/research/espn-draft-strategy-writes.md` where the claim is about
writing the board. Neither is a specification and neither authorizes a feature.

## Quick start

```bash
npm install
npm run verify          # 22 fidelity checks against the documented behaviour
npm run sim             # start the simulator; prints endpoints and credentials
```

The simulator needs no credentials and makes no network calls.

```bash
node src/sim.js --start-in 10 --pick-ms 15000   # fast draft for iteration
node src/sim.js --scenario write-dead           # inject a known failure mode
node src/sim.js --no-bots                       # nobody picks but you
node src/sim.js --hyp livePreferredOverPreDraft=false
```

## Why the simulator is deliberately awkward

A polite simulator would let agent code be written for a world that does not
exist. This one reproduces the behaviour that has actually cost us drafts:

| Behaviour | Consequence if you don't handle it |
|---|---|
| Frames must end with `\n` | Every write is silently discarded on a socket that looks healthy |
| `PING` is answered with `PONG` | The only proof the write path works |
| Silent clients dropped after ~66 s | The heartbeat is load-bearing, not decorative |
| One session per team, either direction | A second client evicts you mid-draft |
| A missed clock latches autopick **on** | Unrecoverable for other teams — the verb carries no teamId |
| `ASSIGN` / `UNDO` refused unless paused | Commissioner verbs need a pause round trip |
| Illegal writes return `ERROR 1 <url-encoded>` | Rejections are explicit, so don't treat silence as rejection |
| `mDraftDetail` reports nothing mid-draft | REST cannot drive live decisions; the socket is the only live source |
| D/ST player ids are negative | A `playerId > 0` filter silently drops every defence; the filled-pick test is `playerId !== -1` |
| `draftStrategy` is on the team endpoint and the league `mTeam` view | Either read returns a truthy `{}` rather than nothing for a team you do not own, so a presence check reports a board that is not there |

`PROVEN` in `src/mockserver.js` is observed ESPN behaviour — changing an entry
means new evidence. `HYPOTHESES` is what we have not established yet; the
defaults are guesses, and `--hyp` flips them so agent code can be tested against
either answer.

## Layout

```
src/sim.js          standalone simulator (socket + REST + opponents)
src/mockserver.js   socket protocol and draft engine
src/rest.js         REST surface: settings, draftStrategy, picks, player pool
src/verify.js       fidelity suite, each assertion citing a doc section
src/run.js          live-draft harness entry point
src/client.js       socket client: framing, reconnection, write-path health
src/state.js        draft state derived from frames
src/controller.js   safety controller — never miss a pick, never latch autopick
src/experiments.js  the experiment battery
src/session.js      credential bootstrap from a Playwright profile
src/init.js         partial INIT decoder (unreliable — see OQ-DRAFT-13)
data/player-index.json  compact player index, derived from captures
```

## Running against a real draft

Requires a logged-in Playwright profile; `playwright` is an optional dependency
for this path only.

```bash
node src/run.js --league <id> --team <n> --profile /path/to/profile --lm --drive-others
```

| Flag | Meaning |
|---|---|
| `--lm` | commissioner verbs available (`PAUSE`, `UNDO`, `SET`, `ASSIGN`) |
| `--drive-others` | pick for the other teams before their clocks expire |
| `--real` | skip experiments that disturb draft-wide state |
| `--observe` | never write; record and report only |
| `--burn-clock` | use the full pick clock instead of picking promptly |

Writes go to `captures/`: every frame as JSONL, a results JSON, and a markdown
report. Captures are gitignored — they contain league and account identifiers.

**Driving the other teams is what preserves testability.** If their clocks
expire they latch into autopick and pick instantly for the rest of the draft,
which removes every off-turn window.

## Rebuilding the player index

`data/player-index.json` is derived from two captured ESPN payloads that are not
committed. To rebuild from fresh captures placed in `artifacts/`:

```bash
node -e 'const fs=require("fs"),P=require("./src/players");P.load();
fs.writeFileSync("data/player-index.json",JSON.stringify(
  P.load().ordered.map(p=>({i:p.id,n:p.name,p:p.pos,r:p.rank,
    j:p.proj==null?null:Math.round(p.proj*10)/10,e:p.eligibleSlots}))));'
```

`src/players.js` prefers raw captures when present and falls back to the
committed index otherwise.
