# ADR 0063: Composed manager tools read their own sources

**Status:** Accepted  
**Date:** September 6, 2026  
**Amends:** The Fantasy Tools MCP clause of
[ADR 0024](0024-three-mcp-shared-source-state.md)  
**Amended by:** [ADR 0091](0091-projections-say-whether-their-game-is-in.md),
for whether a projection holds its player's last game;
[ADR 0120](0120-the-agent-and-its-suite.md), for also taking from the agent
the inputs it reads for itself;
[ADR 0136](0136-fantasy-tools-reads-the-recorded-injury-report.md), for
importing Fantasy Data to read the injury report the recorder kept

## Context

ADR 0024 gave Fantasy Tools MCP pure deterministic calculations, no source
reads, and all input data from the agent. Three deliveries have now failed
against that clause, each in a different way.

**Volume.** The draft board was assembled by carrying the pool through the
model: read the players, distil each to four fields, send them all back as
candidates. The pool is over a thousand players and one tool result is capped
near 32k characters, so it never arrived whole. The agent paged it and priced
replacement against whatever slice it happened to hold. The board still built
and still looked complete, which none of the skill's refusals catch.

**Vocabulary.** The agent-facing ESPN reads were rewritten to name what they
return instead of carrying the platform's ids, because the agent was decoding
those ids from recall. The lineup calculations take the same ids, and no table
reaches the agent, so it supplies them from recall or is refused. A guess that
happens to be right is indistinguishable in the output from one that is not.

**Completeness.** The lineup optimizer needs each player's scheduled kickoff.
No agent-facing read publishes one; the roster row carries the locks that have
already closed, which is that fact collapsed after the event.

One cause underlies all three. A read shaped for a language model and an input
shaped for a calculation are different products: the first wants names,
brevity, and elision, the second wants stable keys, exactness, and every field
whether or not it is usually interesting. Routing the second through the agent
makes the context window part of a numerical pipeline, and its failure mode is
silent, because a board built from a slice of the pool looks like a board.

The repair was already made once, for the draft board, without a record: the
platform adapter reads the pool and computes the board in one call. That
worked. It also put a fantasy-strategy calculation inside the adapter whose
value is that it knows nothing but the platform.

## Decision

The composed layer reads its own sources.

**Fantasy Tools MCP** imports the ESPN library and the installation state
alongside the engine. It performs its own reads through the shared cache and
freshness contract, and exposes tools that answer a question rather than tools
that accept a dataset: build the board, optimize the lineup, validate a
proposed change, rank the rosters. The agent names the question and reads the
answer.

**ESPN Fantasy MCP** returns to platform reads, writes, and connection
maintenance. Calculation leaves it, and it keeps the extractable identity
ADR 0024 valued.

**The engine is unchanged**: source-free, credential-free, deterministic, and
testable without a network. The purity that earns its keep belongs to the
library. Requiring it of the adapter over the library is what pushed the
impurity into the agent's context instead of removing it.

The two servers are two levels of abstraction, the platform and the manager,
rather than data and calculation. A tool belongs to the manager when answering
it takes judgment this project supplies, and to the platform when it is what
the platform holds.

The installation's credentials are a file both processes read, so the composed
layer needs no second setup, no additional secret, and no configuration beyond
what it inherits. Both processes compose the shared cache identically, which
is what holds their combined traffic to what the transport policy is sized
for.

As built, Fantasy Tools performs no writes. Every write and the write-mode
setting stay with the platform adapter, so the composed layer holds a
credential it cannot act with. That is a consequence of what these tools
currently do and not a constraint on what they may do: a composed tool that
must write later uses the same write path, which is a dependency change rather
than a decision. The separation is also the one the approval model already
has, since a tool that computed and wrote in a single call would close over
the point where the owner is asked.

## Consequences

- Three input shapes leave the model-visible catalog along with the prose
  explaining how to assemble them: the board's candidates, the ranking's
  rosters, and the lineup's players and their games. The lineup's starting
  slots go with them, which is what the agent was subtracting the bench from.
- A calculation can use a fact no agent-facing read publishes, so exposing one
  to the agent becomes a question about what the agent should see rather than a
  prerequisite for computing with it.
- Two processes hold the ESPN credential. Both run as one user on one host
  against a file either could already read, and one of them cannot write.
- The composed layer can no longer be tested without an ESPN fixture, where
  before it took its input as arguments. The engine beneath it still can, and
  that is where the arithmetic is.
- A board is still approved by crossing the agent between the tool that builds
  it and the tool that writes it. That payload is carried deliberately, because
  it is what the owner approves.
- The platform adapter can be extracted without carrying this project's
  strategy, which was the stated benefit of ADR 0024's split and was being lost.

## Alternatives rejected

- **Keep the agent as the wire and align the two vocabularies.** Addresses the
  slot mismatch alone. A pool that does not fit in one tool result and a field
  no read publishes are both untouched, and the next divergence arrives the
  next time either surface is improved for its own consumer.
- **Put the composition in the platform adapter.** Already done for the draft
  board, and it works. It makes the ESPN server this project's server.
- **Merge the two servers.** Simpler, and it gives up the extractable platform
  adapter for nothing the composed layer does not already provide.
- **Pass a handle to shared state instead of the data.** Keeps the servers
  apart at the cost of a new concept for the model, a staleness question, and a
  way for the agent to name a snapshot that no longer describes the league. The
  composed layer reading the league directly answers the same need with
  machinery that already exists.
