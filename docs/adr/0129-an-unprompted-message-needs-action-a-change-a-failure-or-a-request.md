# ADR 0129: An unprompted message needs action, a change, a failure, or a request

**Status:** Accepted; amends ADR 0056  
**Date:** December 11, 2026

## Context

ADR 0056 made a changed action the threshold for messaging the owner on a turn they did not start, bounded by two closed lists, and kept any message another rule required. From November 1 to December 11, 52 of the 76 messages one installation sent on such turns asked nothing of the owner. Most came from two readings: a skill's list of what its run reports was taken as a rule requiring the message, and a changed recommendation was sent while the decision it bore on was not yet due.

## Decision

A turn the owner did not start messages them only when they need to act, when the agent changed the league, when something stops the agent working, or when the owner asked to hear it or the job running says to send its result. Everything else ends silent, including a changed recommendation whose decision is not due yet, which waits for the check that makes it.

A skill's report says what a message contains, not whether one is sent. Whether a scheduled run speaks is set on its job, which knows why the turn is running, so the job that recaps a finished draft says to send its result.

## Consequences

- ADR 0056's threshold and its two closed lists give way to this rule. Its priority and rate limit stand.
- A degraded source that leaves the agent able to work no longer reaches the owner on its own.
- The draft tier sheet goes out because the board write it comes with asks for approval (ADR 0128), not as an obligation of its own.
