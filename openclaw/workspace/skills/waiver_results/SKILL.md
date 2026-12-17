---
name: waiver_results
description: Reads what the last waiver run did with the team's claims, carries out the follow-ups the owner approved for after it, and reports only where the outcome differs from the plan. Use it for the check an hour after each waiver run, and when the owner asks what a run did.
user-invocable: true
---

# Waiver results

A run's results wake nothing, so this check is how the team learns what the run did while the players it left unclaimed are still first come, first served. It carries out a plan already approved; deciding what to claim is the weekly roster pass's job, and the pass before the run has already weighed every player who cleared.

## Procedure

1. Read what the last run did with your claims, from the league's activity, your roster and the claims still pending, and read the approvals for later recorded for after that run.

2. Where none of your claims processed and no approval waits on the run, there is nothing to do.

3. For each need and pickup, find who came in, who was lost and why, and which fallback ran.

4. Carry out the follow-ups the approvals cover, in this order: an outright add the plan put after the run in place of a claim, and a free agent for a need that came up empty, found by running `fantasy_find_week_targets` afresh, each where the league opens a free-agent window after a run and the player is still there; the injured reserve move once a stash has landed; a stash into an empty injured reserve slot, where the stash is a free agent, made by dropping a player who came in at this run on his own and adding him straight back once the stash is in the slot; any placeholder add; any pending claim re-pointed to drop the placeholder. An add at a position you hold the league's limit of has to drop a player of that position, so check each pair with `fantasy_validate_transaction` first. The lineup is the lineup checks' to set.

5. Remove each approval once it is spent, or once its condition can no longer happen.

6. A player dropped in the run goes back on waivers and clears at the first run a full waiver period later; the checks before that run judge him.

## What is yours

What the run did, the roster and lineup it left, and the writes and what they did are deterministic. Take them as they come.

Yours is which branch of the plan ran, whether a follow-up still serves its purpose as approved, and what the summary says.

## Reporting

Say each write you made, naming the approval it rests on. Say nothing about how the claims went, the lost ones and the fallbacks that came in behind them included, unless the run leaves something that now needs the owner, such as a need nothing covers or a follow-up you could not make. Then say that, with as much of the run as bears on it, by name: who came in, who was lost and why, and what you did afterwards.
