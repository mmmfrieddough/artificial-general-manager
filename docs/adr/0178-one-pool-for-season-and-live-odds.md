# ADR 0178: One pool of workers for the season and the live week

**Status:** Accepted. Extends ADR 0173
**Date:** December 27, 2026

## Context

The live week can fall behind when several games change at once. Runs are independent, but a pool for each job would put background work in competition with the play or decision at the front of the queue.

## Decision

The model service shares one pool across the cores available to it, at lower scheduling priority so the gateway can answer. Workers are processes while the interpreter lock is on and threads when it is off. A large urgent decision can use the whole pool. Other seasons at the same priority can run together. A short season run stays on one core because starting workers can take longer than playing it.

Workers draw numbered ranges. The service adds the season counts, keeping floating-point additions in run order so a change of worker count cannot move an answer. For the live week it sends out blocks of a single game, including the first few blocks after a play. The service alone holds the week's draws, so an unchanged game costs no more draws however the work is divided.

## Consequences

Each worker process that draws games loads the fitted model. A new play can wait for the current group of blocks to finish, but there is no backlog of blocks assigned to workers beyond that group.
