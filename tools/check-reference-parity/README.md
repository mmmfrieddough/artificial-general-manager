# Reference parity check

Fails when the current fantasy reference assembles a source read that no MCP
adapter makes.

```bash
python3 check.py
```

Python standard library only, and it anchors its own path, so it runs from any
directory. Exit status 1 lists every unretrievable read; exit status 2 means the
check could not read the packages it compares and is reporting nothing rather
than parity.

## Why it guards anything

The reference is one immutable snapshot for a whole outer turn. A workflow that
finds a fact stale part way through cannot re-read it, so it has to ask a
semantic tool for that fact instead. Where no adapter makes the read, there is
nothing to ask, and nothing anywhere says so: the assembly imports, the block
renders, the turn succeeds, and the agent answers from a stale figure or from
the absence of one.

That is not hypothetical. `read_league_schedule` reached the reference and no
tool for the months between #43 and #376, and the exercise in #266 shows what it
cost: an opponent question with no read behind it, and a bye answered from a
missing projection, which is a different fact.

## What it compares

The shared application operations live in `espn_fantasy` and `fantasy_data`, and
both sides import their reads from there, except the one the reference reaches
through the season model, whose module is read as part of the reference for that
reason. The check parses every module in each package below, takes the names
imported from those two packages that begin with `read_`, keeps the ones the
module calls, and requires the reference's set to be covered by the adapters'
set. An aliased import is compared under its exported name.

| Package | Read as |
| --- | --- |
| `packages/fantasy-reference/src/fantasy_reference` | what the reference renders from |
| `packages/fantasy-state/src/fantasy_state/season_model.py` | what the reference plays the season out from |
| `packages/espn-fantasy-mcp/src/espn_fantasy_mcp` | what the agent can ask ESPN for |
| `packages/fantasy-data-mcp/src/fantasy_data_mcp` | what the agent can ask the data source for |
| `packages/fantasy-tools-mcp/src/fantasy_tools_mcp` | what the agent can ask to have calculated |

An adapter reading more than the reference is not a failure. Parity runs one
way: every fact the reference renders is retrievable, not the reverse.

## What it does not cover

**Fields.** Parity holds here as soon as both sides call the same operation,
whether or not the adapter passes the field through. The bye, the NFL opponent
and the kickoff all sat behind `read_nfl_season_schedule`, which both sides
already called, so this check was silent on them while they were unretrievable.
Catching that needs a hand-written table mapping each rendered fact to the field
that carries it, and a table nothing forces you to update is a check that cannot
fail.

**Whether a tool is released.** A read made by a tool held back from
`openclaw/config/openclaw.json` counts here. `tests/test_agent_tool_filters.py`
is what asserts that every registered tool is one the agent can see.

**Dead code.** A read in an adapter that no tool reaches still counts.
