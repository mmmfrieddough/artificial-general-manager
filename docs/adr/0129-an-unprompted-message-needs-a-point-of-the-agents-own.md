# ADR 0129: An unprompted message needs a point of the agent's own

**Status:** Accepted; amends ADR 0056 and ADR 0101  
**Date:** December 12, 2026

## Context

ADR 0056 made a changed action the threshold for messaging the owner on a turn they did not start, bounded by two closed lists, and kept any message another rule required. From November 1 to December 11, 52 of the 76 messages one installation sent on such turns asked nothing of the owner, and many reported only what the agent saw or checked. A skill's list of what its run reports was taken as a rule requiring the message, and an event or a check was reported because it happened.

## Decision

A turn the owner did not start messages them only when the agent has a point of its own: something it would have them do or decide, a change it made to their team that they have not already approved, something they asked to be told, or something that stops it working. Seeing something is not a point. A move in the league, a status change, a figure that moved, a check that found what it expected, and the outcome of something the owner already approved stay quiet, as does a conclusion already given.

A skill's reporting section says what a message contains, not whether one is sent. A skill whose output is worth reading for its own sake can settle that for its own runs, as the draft recap does, and most skills say neither.

A write that carries out a concrete approval for later is something the owner already agreed to, and goes unannounced. A write on standing authority is a change they have not seen, and the agent still says it.

## Consequences

- ADR 0056's threshold and its two closed lists give way to this rule. Its priority and rate limit stand.
- ADR 0101's report of every write made on an entry now covers standing authority only.
- A degraded source that leaves the agent able to work no longer reaches the owner on its own.

## Alternatives rejected

- Messaging only when the owner must act, which keeps to itself a recommendation the owner would want, and a closed list of what to send, which cannot name everything worth saying.
- A flag on the job that runs a skill, rather than on the skill. Whether an output is worth reading for its own sake is a property of the skill, whichever job runs it.
