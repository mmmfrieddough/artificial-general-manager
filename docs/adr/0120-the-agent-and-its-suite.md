# ADR 0120: The agent is a power user, and the system is its suite

**Status:** Accepted; amends ADR 0004, ADR 0020, ADR 0045, ADR 0062, ADR 0063,
and ADR 0096
**Date:** December 8, 2026

## Context

No record said how the deployed agent relates to the rest of the system, so
each tool, skill, and reference block was argued on its own. The early records
kept the tool surface narrow: few operations, each read admitted for one
consumer and bounded by a scope the caller had to supply, the season fixed, and
calculations that answer a question rather than accept a dataset. Later records
moved the other way one area at a time. The agent became the operator of its
own writes, with ESPN's refusal as the legality backstop (ADR 0045, ADR 0048),
and the reads came to follow what a manager does on ESPN's site (ADR 0086). The
surface that resulted checks in code some of what it elsewhere leaves to ESPN,
takes any team in one tool and only the owner's in the next, refuses requests
it could answer, and fixes strategy in constants no caller can change.

## Decision

The deployed agent is an expert fantasy manager working an advanced suite of
tools, and the system is that suite. It is an agent so that its reasoning, not
rules written in code, makes the judgment calls.

- **Tools** show every state a manager might need, carry out every action a
  manager can take, and do the work a program does better. By default they are
  plain. A tool over an ESPN request wraps it one to one, does no processing or
  gatekeeping the agent cannot drill beneath, and leaves refusing a bad input to
  ESPN. The suite exposes what ESPN offers rather than a tool for each task. A
  tool holds no opinion or procedure, never refuses a request it could answer
  because it looks useless, warning at most, and takes as an input anything it
  would read from live state, defaulting to that state. A tool departs from
  these defaults only for a stated reason. Within the scope of the fantasy game,
  nothing is limited artificially.
- **Skills, the operating contract, and the strategy** are the agent.
  Procedure, opinion, and judgment live there, as prose the agent reasons with.
- **The reference** is the agent's homepage and background, and everything it
  shows can be read on demand.

## Consequences

- ADR 0004's narrow operations become a tool for each thing ESPN offers. Raw
  ESPN writes and credentials stay out of the agent's reach.
- ADR 0020's minimal catalog governs what lies outside the fantasy game. Inside
  it, a tool needs no argument beyond the state or action it exposes, which
  also withdraws ADR 0096's admission of each data tool by the decision it
  serves.
- ADR 0045's condition that a new write capability argue its candidates come
  from the engine gives way: a write wraps ESPN's request, and ESPN's refusal
  remains the legality backstop.
- ADR 0062's required scope and fixed season give way: a read takes the inputs
  its source takes, defaulting to the installation's season.
- ADR 0063's composed tools still read their own sources, and take those
  inputs from the agent when it passes them.
- What already exists is not changed by this record, including the
  notification threshold (ADR 0056) and the default approval stance
  (ADR 0101), and much of it is expected to change or go for reasons of its
  own. The departures found when it was written are tracked in #648. None of
  them is a pattern for new work.
- Every tool's schema is in every prompt. Exposing what ESPN offers in place of
  a tool per task offsets the growth that each added manager action brings.
