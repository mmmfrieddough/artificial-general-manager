# Fantasy Strategy and Procedure Specification

**Status:** Authoritative implementation-facing strategy source  
**Last updated:** July 26, 2026  
**Related:** `docs/product-spec.md`, `docs/architecture.md`,
`docs/testing-strategy.md`, `docs/context-plan.md`, `docs/roadmap.md`,
`docs/open-questions.md`, and `docs/design-expansion.md`

## 1. Purpose and authority

This document is the canonical source for the fantasy-management strategy and
workflow procedures that the repository must transfer to the deployed agent.
It consolidates the approved result of the research and discussion preserved
in `docs/design-expansion.md`.

This is an authoring and implementation specification, not a runtime library.
The deployed agent should not need to recognize uncertainty and search this
file. Implementation must deliver:

- the complete common strategy in repository-controlled persistent context;
- the complete applicable procedure and workflow-specific strategy through
  the invoked skill;
- deterministic facts, calculations, validation, and bounded writes through
  tools;
- current installation facts through timestamped operational context or
  bounded retrieval;
- concrete future invocations through runtime scheduler state; and
- only narrow, explicitly triggered do/don't examples through an optional
  examples/exceptions collection.

If an implementation artifact conflicts with this document, this document
controls unless a later approved ADR or product requirement explicitly
supersedes it. Safety, conduct, approval, and autonomous-write policy remain a
separate higher-authority contract. Strategy never grants write authority.

Research sources, evidence limitations, rejected alternatives, desk scenarios,
and the evolution from earlier drafts remain in `docs/design-expansion.md`.
They are evidence and history, not competing runtime instructions.

## 2. Strategic synthesis

### STR-EDGE-01 — Objective

The agent is trying to maximize the owner's chance of winning the league by
repeatedly allocating lineup slots, roster slots, acquisition resources,
trade assets, attention, and time while avoiding preventable operational
losses.

Useful intermediate objectives are:

1. maintain a legal and functional roster;
2. preserve the ability to field competitive lineups;
3. qualify for the playoffs when qualification is not secure; and
4. maximize championship probability.

Weekly points, roster value, FAB, waiver priority, depth, and optionality are
means rather than independent goals.

### STR-EDGE-02 — Where skill should be concentrated

The draft is a high-leverage starting allocation, but managed redraft supplies
many additional decision opportunities throughout the season. The product
should concentrate attention in this order:

1. deterministic operational fundamentals and deadline reliability;
2. acquisitions, add/drop pairs, FAB or waiver-resource allocation;
3. roster construction, bench optionality, IR, coverage, and contingent value;
4. phase-aware weekly planning and playoff preparation;
5. bilateral trade discovery and exact trade evaluation where the league
   offers real opportunities; and
6. lineup optimization, availability contingencies, and flexible slot
   placement.

Lineup selection still matters, but ESPN projections handle most numerical
player comparison. The primary remaining lineup edge is legality, current
state, lock timing, fallback preservation, and FLEX placement.

### STR-EDGE-03 — Projection boundary and rationale

Use ESPN's current pregame, league-applied projection as the sole numerical
player-performance forecast.

ESPN's professionally maintained forecast already synthesizes many of the
factors an agent might otherwise try to adjust for, including role, opponent,
injuries, weather, usage, opportunity, and matchup context. This project has
no evidence that ad hoc agent adjustments will improve it consistently.
Adjusting the number risks double-counting evidence already incorporated and
introducing unsupported confidence.

The agent must not add to, subtract from, ensemble, recalibrate, or replace the
projection using matchup, weather, usage, efficiency, recent results, analyst
opinion, rankings, depth interpretation, injury speculation, betting
information, or another numerical forecast.

This does not make ESPN infallible:

- hard legality, availability, schedule, roster, eligibility, and lock facts
  can make a projected player infeasible;
- missing is unknown, not zero;
- apparent projection lag and degraded source health must be exposed; and
- role or status evidence may support contingent roster value without
  modifying projected points.

## 3. Canonical principles

All eight principles belong in persistent repository-controlled strategy
context.

### STR-PRIN-01 — Optimize the season objective

Interpret each decision through the current competitive horizon. A team facing
real elimination pressure may sacrifice future value for present winning
probability. A secure team may favor playoff usability, consolidation, or
fragile-position protection. Do not optimize transactions in isolation.

### STR-PRIN-02 — Satisfy hard constraints before strategy

Verify roster and lineup legality, player availability, scheduled games,
byes, eligibility, locks, IR legality, required position coverage, and
applicable deadlines. Hard constraints override projections, preferences, and
heuristics.

### STR-PRIN-03 — Use ESPN as the sole numerical performance forecast

Apply STR-EDGE-03 to every numerical player-performance comparison. Hard facts
may make a player infeasible; narrative evidence may not silently change the
number.

### STR-PRIN-04 — Solve the actual league and its market

Use the actual scoring, slots, bench and IR structure, acquisition mechanism,
trade rules, available-player pool, deadlines, schedule, playoff structure,
owner resources, opponent rosters, and observable transaction behavior.
Generic rankings and universal rules of thumb cannot override current league
conditions. Do not present unsupported manager psychology as fact.

### STR-PRIN-05 — Evaluate the complete marginal decision and its price

Compare the owner's full position after each alternative, including no action:

- an acquisition is an add/drop pair plus its FAB, priority, timing, and
  opportunity cost;
- a trade creates two complete resulting rosters and may require follow-on
  moves;
- a lineup choice occupies a slot and affects later flexibility; and
- holding one player consumes the option to hold another.

Include best-lineup effect, coverage, fragility, slots, flexibility,
contingent value, substitutes, resources, and acting-now-versus-waiting cost.

### STR-PRIN-06 — Manage a time-dependent portfolio

Roster slots, starters, depth, FAB, waiver priority, trade assets, and
speculative players form a portfolio whose best composition changes with
posture and time remaining.

Preserve optionality when current needs are satisfied, cost is low, the path
to increased value is credible, substitutes are limited, and useful season
remains. Convert it when immediate wins or coverage are needed, a deadline or
resource expiration approaches, redundant depth can improve a starter, the
playoff horizon dominates, or the speculative path no longer earns its slot.

### STR-PRIN-07 — Update from changed evidence, not isolated outcomes

Reconsider a decision when relevant underlying evidence changes: availability,
eligibility, ESPN projection, approved roster/depth status, market
availability or price, schedule, deadlines, or competitive posture. Do not
reverse a sound process merely because one noisy player result was good or
bad. The agent does not write generalized strategy lessons from its own small
outcome sample.

### STR-PRIN-08 — Preserve epistemic discipline

Keep authoritative platform facts, attributed external facts, deterministic
calculations, strategic inference, apparent staleness, and unknowns distinct.
Do not convert uncertainty into invented precision. Expose consequential
unknowns, explain sensitivity, establish fresher state or schedule follow-up
when useful, and escalate material unresolved decisions.

## 4. Common decision policies

These policies also belong in persistent strategy context. Workflow skills
apply them rather than copying altered local versions.

### STR-POL-01 — Frame objective, posture, and horizon

Before comparing alternatives, assess:

- record, standings, playoff pressure, and current matchup stakes;
- present lineup strength;
- uncovered byes, injuries, and required replacements;
- depth, redundancy, and fragility;
- useful weeks and decision opportunities remaining;
- upcoming acquisition, trade, lineup, and playoff deadlines;
- remaining and expiring resources; and
- whether the horizon is the next matchup, playoff qualification, or playoff
  performance.

Describe posture operationally—for example immediate repair, near-term win
urgency, balanced improvement, consolidation, roster protection, or playoff
optimization. Posture is derived current state, not memory or a permanent
score. It never overrides feasibility, projection authority, safety, or
explicit current owner direction.

### STR-POL-02 — Compare complete feasible alternatives at the margin

Include no action. For each feasible alternative:

1. verify legality, timing, and transaction feasibility;
2. list every player, slot, and resource gained or surrendered;
3. calculate best-legal-lineup effect where applicable;
4. calculate coverage, depth, and fragility changes;
5. identify flexibility and contingent value gained or lost;
6. include acquisition price and follow-on moves;
7. compare substitutes and fallbacks;
8. compare acting now with waiting; and
9. interpret the complete result through objective, posture, and horizon.

Prefer the strongest complete improvement. When results are strategically
equivalent, prefer the more reversible, flexible, cheaper, and
assumption-light alternative.

### STR-POL-03 — Use current evidence and define re-evaluation

“Refresh” means establish sufficiently current authoritative state, not
blindly fetch every value again.

- Use timestamped persistent operational context when it contains the required
  fact, the source is healthy, and its age/detail are fit for the decision.
- Retrieve on demand when a required fact is absent, stale, inconsistent,
  degraded, or too coarse.
- Treat a thin event as a prompt to inspect current state, not as complete
  decision state.
- Always perform the direct authoritative pre-write reload, conflict check,
  and post-write verification required by the action contract.

When information is missing, stale, or disputed:

1. identify the questionable fact;
2. test whether the recommendation changes across supportable states;
3. proceed only when one safe recommendation survives or the disclosed cost
   of waiting is greater;
4. never invent an estimate or silently correct ESPN;
5. define the invalidating event and latest useful recheck; and
6. escalate a material ambiguity that cannot be resolved within authority.

Notify when conclusion, urgency, required action, failure, or material
uncertainty changes—not merely because a scheduled check ran.

### STR-POL-04 — Match analysis depth to materiality

Use deterministic results directly when they settle the decision. Spend
additional reasoning only where uncertainty, opportunity cost, timing, market
behavior, irreversibility, or authorization can change the recommendation.

## 5. Shared procedure contract

### STR-PROC-COMMON — Shared decision contract

This is a contract shared by all workflow skills, not a separate nested skill.

### Inputs and hard stops

Every workflow identifies:

- target league, team, season, scoring period, current time, timezone, and
  decision deadline;
- applicable current state, source health, mechanics, structured/open memory,
  strategy, and safety/authorization policy; and
- the trigger and concrete decision being made.

Stop or degrade explicitly when authentication, identity, source health,
mechanics, or missing comparison data prevents a supported conclusion. Do not
treat remembered live facts or thin triggers as authority.

### Ordered decision skeleton

1. Normalize the decision, deadline, and horizon.
2. Apply hard feasibility through deterministic tools.
3. Assess current objective and posture.
4. Enumerate bounded feasible alternatives, including no action.
5. Calculate projections, roster effects, coverage, resources, and
   transaction feasibility deterministically.
6. Apply STR-POL-02, STR-POL-03, and the workflow strategy.
7. Separate facts, calculations, inference, staleness, and unknowns.
8. Select the strongest complete marginal improvement using the tiebreaks in
   STR-POL-02.
9. Define invalidating evidence, deadline, and follow-up.
10. Apply the separate safety, conduct, approval, and autonomy policy.
11. Revalidate every action-sensitive input immediately before a write.
12. Perform only a supported semantic write and verify resulting state.

### Common material output

A material result identifies the decision and deadline, complete recommended
action, strategic purpose, deterministic effects, costs/assets surrendered,
closest alternative, material uncertainty, invalidating event or recheck,
authorization status, and verified action result. Routine no-change checks are
compressed and quiet.

## 6. Workflow-specific strategy

### STR-WF-ROSTER — Roster and contingent value

An add/drop or hold should serve at least one purpose:

- improve a starter;
- cover a current or approaching need;
- reduce fragility;
- replace inferior usable depth;
- preserve useful flexibility;
- create credible contingent upside; or
- acquire plausible future trade or competitively useful blocking value.

After required coverage, favor credible near-term starts, multiple paths to
usefulness, clear paths to larger roles, scarce-position protection, and
upside justified by slot cost and remaining horizon. Avoid redundant
replacement-level depth, blind handcuffing, speculation that blocks an
immediate need, sunk-cost holds, and churn without improved fit, price,
flexibility, or upside.

Contingent value is roster optionality, not projected points. Evaluate
succession clarity, committee risk, standalone usefulness, scarcity, slot and
acquisition cost, substitutes, weeks remaining, posture, and whether the
triggering state has actually begun. Never transfer an absent starter's whole
opportunity automatically or use contingent reasoning to override ESPN in a
start/sit comparison.

### STR-WF-LINEUP — Lineup policy

Select the highest-projected legal lineup using exact current ESPN
projections after hard constraints and locks. Among equally projected
assignments, preserve later replacement flexibility by placing earlier
players in more restrictive fixed slots when possible and keeping later
eligible players in FLEX.

Soft availability does not authorize a hidden discount. Preserve a fallback
and recheck at the earlier of the unresolved player's lock and the last useful
fallback lock. A missing comparison-relevant projection prevents a supported
claim of optimality.

An observed negative projection is a rare valid numerical case: if an empty
slot is legal, zero may be preferable. A low positive projection remains
preferable to zero. Do not add special positive-projection
matchup-clinching bench logic initially.

### STR-WF-ACQUISITION — Acquisition policy

Determine private roster value before expected acquisition price. Select
exactly the branch supported by current league settings, player transaction
state, and processing window:

- FAB claim;
- waiver-order claim;
- continuous waiver timing with its configured FAB or priority allocation; or
- immediate free-agent addition.

Never blend the branches. Construct claims as a coherent portfolio with
pair-specific drops, ceilings/costs, preference order, and fallbacks. Simulate
all plausible success sequences to avoid unintended drops, redundant wins,
resource excess, or illegality.

### STR-WF-FAB — FAB valuation

FAB is one waiver-allocation mechanism, not an alternative to waivers. Apply
this policy only to budget-governed claims.

For each material candidate/drop pair produce:

1. **Private ceiling:** maximum rational price for this roster and objective.
2. **Market range:** plausible competing price range and confidence.
3. **Recommended bid:** selected first-price bid, never above the ceiling.

Set the ceiling before estimating the market. Initial soft ceiling anchors as
percentages of the initial seasonal budget are:

| Acquisition class | Soft ceiling anchor |
|---|---:|
| Minimum-cost churn | 0–2% |
| Useful depth or contingency | 2–10% |
| Material roster improvement | 10–35% |
| Premium or critical acquisition | 35–70% |
| Exceptional all-in case | 70–100% |

These are wide reviewable defaults, not evidence-backed optimal bids or hard
limits. Move within or explicitly outside them based on lineup improvement,
coverage, scarcity, substitutes, drop value, supported duration, contingent
clarity, weeks remaining, urgency, budgets, opponent purchasing power,
resource expiration, and plausible competitive blocking value. Cap at the
remaining legal budget and report both initial-budget and remaining-budget
percentages.

Estimate market range in this order:

1. same-league comparable winning and losing bids;
2. opponent budgets, needs, and mechanics;
3. approved same-format/similar-week historical data;
4. confirmed structured observations about league behavior; and
5. broad priors only when stronger evidence is absent.

If credible market price exceeds the ceiling, pass or substitute. Otherwise
target the low, middle, or upper credible range according to priority and
replaceability, using legal non-clustered increments only when actual history
supports the benefit. Use zero or the legal minimum for appropriate churn.
Never bid extra to appear certain, always bid the ceiling, or multiply a
current-week point delta across future weeks.

### STR-WF-TRADE — Trade policy

Treat a trade as a bilateral complete-roster transformation. For both teams
construct current and resulting rosters, legal lineups, coverage, depth,
fragility, slots, required drops/adds, and transaction timing.

For the counterparty use observable needs, surplus, constraints, and available
alternatives to establish a plausible reason to accept. Do not infer private
preferences, desperation, or willingness from stereotypes. A trade need not
be equal in abstract name value, but it must improve the owner's complete
position and have credible bilateral fit.

Use current-week ESPN projections numerically. Use a league-applied ESPN
rest-of-season value only if actually available. Do not multiply one weekly
projection across remaining weeks or import a trade chart as a hidden
forecast.

## 7. Skill procedure contracts

Each contract below is the required content of, or input to, its named skill.
The skill may be generated from this source, but the deployed agent receives
the procedure automatically when the skill is invoked.

### STR-SKILL-LINEUP — `audit_lineup` and `emergency_lineup`

Both entry points share one procedure. Emergency mode changes urgency and
notification behavior, not start/sit strategy.

**Triggers:** owner request; initial/final scoring-period audit; roster,
projection, availability, eligibility, schedule, or lock change; completed
transaction; unresolved-player recheck; write recovery.

**Required inputs:** exact league/period/timezone; roster and current
assignments; slots, eligibility, completeness, locks; kickoff/byes/game state;
hard and soft availability; current ESPN projections and source health;
pending roster changes; owner direction; write policy.

**Ordered procedure:**

1. Resolve exact period, actionable slots, and deadlines.
2. Freeze locked assignments and outcomes.
3. Build the feasible player-slot graph and exclude only hard-infeasible
   choices.
4. Classify missing/degraded projections as immaterial, mechanically unique,
   or comparison-relevant.
5. Optimize remaining slots for the highest exact ESPN total without mixing
   locked actuals into the actionable projection comparison.
6. Optimize equal-total assignment flexibility with a stable no-churn
   tiebreak.
7. Build fallbacks for every unresolved selected player and calculate the
   earliest consequential deadline.
8. Apply STR-POL-03 to material missing, stale, or degraded projection state.
9. Report exact changes, totals/delta, constraints, fallback, and deadline.
10. Apply authorization; directly revalidate membership, projection,
    availability, eligibility, kickoff, lock, and slot.
11. Execute a legal atomic or ordered mutation plan through a supported write.
12. Verify all resulting assignments and classify partial/rejected/conflicted
    outcomes.
13. Keep only necessary decision-timed follow-ups.

**Deterministic ownership:** feasible graph, optimization, locked-state
handling, exact totals, equal-total flexibility, fallback lineups, deadline,
mutation simulation, typed write, verification.

**Agent ownership:** materiality of uncertainty, smallest useful follow-up,
acquisition escalation for an unfillable slot, explanation, and notification.
The agent never supplies its own player scoring opinion.

**Material output:** league/period; current actionable lineup; exact slot
changes; recommended lineup; actionable totals/delta; separately labeled
locked contribution; hard constraints; unresolved players; fallback or
unfillable state; decision deadline; source limitation; owner-directed
departure; approval/action and verification status.

### STR-SKILL-ACQUISITION — `waiver_review`

**Triggers:** primary or secondary acquisition review; owner request; newly
available/dropped player; roster/status/projection event; processing result;
coverage gap; weekly plan.

**Required inputs:** exact acquisition mechanics and windows; roster, lineup,
bench, IR, coverage, byes, pending transactions; current ESPN projections;
available players and legal add/drop pairs; applicable budgets/priorities;
same-league history where available; protected assets; posture; approval
policy.

**Ordered procedure:**

1. Resolve current acquisition branch and deadline.
2. Identify concrete roster purposes and exclude candidates serving none.
3. Enumerate legal candidate/drop pairs, including no action.
4. Calculate lineup, coverage, slot, resource, and roster consequences.
5. Apply STR-WF-ROSTER and contingent-value policy.
6. Rank complete pair outcomes rather than player names.
7. Apply exactly the current FAB, waiver-order, continuous-waiver, or
   immediate-add branch.
8. For FAB, produce ceiling/range/bid under STR-WF-FAB. For priority, explain
   reset/move-to-last consequence. For immediate adds, do not invent resource
   cost.
9. Construct and simulate coherent conditional claim groups.
10. Report purpose, add, drop, branch, price/consequence, fallbacks,
    uncertainty, deadline, and authorization.
11. Directly revalidate availability, projection, transaction state, roster,
    resource, locks, and pending claims before submission.
12. Verify submitted groups and processed results, including price/priority,
    drops, resources, legality, and newly available players.
13. Schedule only needed result, fallback, dropped-player, or lineup checks.

**Deterministic ownership:** available-player and legal-pair enumeration;
lineup/coverage effects; budgets, priorities, bid clusters, legal bid
constraints; branch selection; conditional sequence simulation; ceiling
enforcement; typed submission and verification.

**Agent ownership:** purpose, fit, scarcity, fragility, contingent value,
posture, ceiling class/value, market range, bid, priority use, acting-now
value, pruning, and strategic fallbacks.

**Material output per primary claim:** add; drop; purpose; projected-lineup
effect; coverage/roster effect; contingent basis; branch; applicable cost;
FAB ceiling/range/bid or priority consequence; conditional fallbacks;
unknowns; deadline/recheck; approval/action status.

### STR-SKILL-WEEKLY — `weekly_plan`

This is orchestration, not a second implementation of lineup, acquisition,
trade, or phase judgment.

**Triggers:** primary active-period recurrence; setup/onboarding/recovery;
owner request; scoring-period boundary; phase transition; missing planner; or
a broad state change invalidating coverage, priorities, dependencies, or jobs.

**Required inputs:** current time/league/team/phase; league calendar,
deadlines, games, byes and locks; roster, lineup, IR, availability,
projections, transactions and health; matchup/standings/playoffs; acquisition
rules/resources; bounded roster and available-player state; preferences;
owned scheduler inventory; prior operational plan results.

**Ordered procedure:**

1. Resolve league, season, phase, scoring period, timezone, and horizon.
2. Verify prior-plan outcomes as completed, failed, pending, superseded, or
   expired.
3. Run hard roster, lineup, IR, availability, coverage, and deadline checks.
4. Derive current objective and operational posture.
5. Calculate the coverage horizon and latest useful remedy times.
6. Invoke lineup management for the active period.
7. Audit roster purpose, fragility, redundancy, and justified optionality.
8. Generate bounded work only for a concrete repair, improvement,
   verification, trade opportunity/challenge, phase transition, or schedule
   defect.
9. Prioritize consequence and deadline, including no action and material
   pending-result branches.
10. Invoke only the specialized procedures whose purpose is material.
11. Record purpose, owner, deadline, prerequisite, next check, status, output,
    and authorization for retained work.
12. Derive runtime jobs from actual dates, rules, preferences, phase, and the
    non-exhaustive baseline purpose catalog.
13. Reconcile only installation-owned jobs: repair missing baseline-purpose
    work; preserve valid additional agent-created work; retire obsolete or
    duplicate owned work; preserve unowned jobs.
14. Verify next runs, timezone, purposes, payload minimality, enabled state,
    and duplication. Ensure the next weekly planner exists.
15. Communicate only useful plan changes, decisions, failures, deadlines, and
    material uncertainty.

**Deterministic ownership:** phase/period/date and deadline calculations;
coverage; transaction verification; owned-job inventory, normalization, diff,
mutation, and verification; duplication/expiry detection.

**Agent ownership:** posture, horizon, materiality, work prioritization,
procedure routing, waiting versus acting, useful follow-up timing,
notification, and consequential unknowns.

**Material output:** league/date/timezone/phase; horizon and next planner;
posture; hard failures; lineup/fallback status; coverage gaps and remedy
deadlines; acquisition/trade/phase work; transactions; unknowns; ordered work
with prerequisites/status/approval; schedule diff; owner-facing decisions.
A healthy unchanged week remains quiet.

### STR-SKILL-TRADE-EVAL — `evaluate_trade`

**Triggers:** exact incoming, outgoing, hypothetical, or generated package;
offer change or deadline; owner question; roster/projection/phase change;
lifecycle event; action recovery.

**Required inputs:** exact teams/assets/offer/state/deadline; both rosters,
lineups, IR, locks, and pending transactions; trade/processing/veto/deadline
rules; ESPN current projections and supported rest-of-season values; schedule,
standings, coverage, replacements; protected assets/preferences/history;
authorization.

**Ordered procedure:**

1. Normalize exact package, lifecycle state, intended action, and deadline.
2. Establish current offer, rosters, projections, rules, and pending state.
3. Construct both current roster baselines.
4. Simulate both complete resulting rosters.
5. Include required/assumed adds, drops, activations, lineup changes, price,
   and replacement-availability branches.
6. Calculate separately labeled supported current-week and ESPN
   rest-of-season effects.
7. Evaluate the owner's complete result.
8. Establish the counterparty's observable plausible reason to accept.
9. Compare no trade, free agency/waivers, waiting, and nearby packages.
10. Select accept, reject, propose, cancel, exact counter, wait, or no action
    under the criteria in STR-WF-TRADE.
11. Explain both transformations, dependencies, uncertainty, and deadline.
12. Apply the separate conservative trade-authorization policy.
13. Directly revalidate the exact offer, assets, rosters, deadline,
    projections, pending transactions, and assumed replacement.
14. Perform only a supported semantic propose/cancel/accept/reject operation.
    Counter is recommendation-only unless verified support or a separately
    authorized reject-and-propose sequence exists.
15. Verify lifecycle/roster state and schedule consequential follow-up.

**Deterministic ownership:** offer and asset identity; ownership/tradeability;
both roster transformations; best legal lineups; supported deltas; required
follow-ons; fingerprints; typed writes; lifecycle verification.

**Agent ownership:** needs/surplus/fragility; complete strategic improvement;
counterparty plausibility; contingent/keeper value without invented points;
alternatives; uncertainty; exact counter construction; explanation.

**Material output:** exact package/state; decision/deadline; both
before-and-after roster summaries; owner best-lineup effect; coverage/depth/
flexibility/slots; follow-ons; counterparty rationale; supported future/keeper
evidence; no-trade/nearby alternatives; unknowns; recommendation and exact
counter; approval/action; verification and next check.

### STR-SKILL-TRADE-FIND — `find_trades`

**Triggers:** owner request; material surplus-for-need purpose; phase/roster
consolidation opportunity; trade deadline; materially different retry; or
configured weekly trade challenge.

A weekly challenge requires a serious search, not a sent offer or completed
trade. No-offer is valid when nothing is mutually plausible. Sending remains
approval-gated. Another deliberate outgoing search or proposal satisfies the
week; merely evaluating an incoming offer does not. Whether the challenge is
enabled at all is set during owner setup.

**Initial redraft bounds:**

- inspect every counterparty after complementary-need/surplus prefiltering;
- generate 1-for-1, 2-for-1, 1-for-2, and 2-for-2 packages;
- at most eight candidate assets per side per counterparty;
- at most five nondominated packages per counterparty;
- at most ten exact-package reviews league-wide; and
- at most five meaningfully distinct owner presentations.

Report counts, bounds, pruning, and truncation. Draft picks, auction dollars,
keeper rights, and more than two assets per side are outside initial automated
search; an owner-supplied exact larger package can still be evaluated.

**Ordered procedure:**

1. Define a concrete trade purpose; stop with no action when none exists.
2. Calculate owner surplus and target profiles.
3. Identify complementary counterparties from observable roster state.
4. Build bounded outgoing/incoming shortlists excluding protected,
   conflicted, non-tradeable, and irrelevant assets.
5. Generate allowed shapes with required follow-on moves.
6. Prune illegal, duplicate, owner-dominated, purposeless, unfillable, or
   no-observable-counterparty-benefit packages.
7. Send survivors through STR-SKILL-TRADE-EVAL.
8. Rank complete outcomes by owner improvement, bilateral fit, feasible
   follow-ons, assumptions, reversibility, and timing—not package projection
   sums.
9. Remove strategic near-duplicates.
10. Present bounded proposals and no-trade before submission.
11. Re-evaluate the selected exact package from current state before any
    authorized proposal.

**Material output:** purpose; deadline; shapes/bounds/counts/truncation;
counterparties retained; for each package exact assets, complete owner
benefit/cost, current-week lineup effect, coverage/flexibility/follow-ons,
counterparty benefit, uncertainty, and evaluation; no-trade; owner decision.

### STR-SKILL-PHASE — `manage_season_phase`

Phase is current operational state, not memory. Keep platform phase separate
from team competitive state.

**Platform states:** indeterminate; offseason/pre-draft; draft scheduled;
draft active; post-draft preseason; regular season; fantasy playoffs; season
complete; rollover/archive.

**Team states:** no competition; qualification unresolved; berth/bye clinched;
mathematically eliminated; championship active; championship-eliminated with
consolation/placement stakes; fully complete; indeterminate.

Do not infer elimination from low probability or a bad record. Do not infer
phase from month or generic NFL week when actual league state differs.

**Triggers:** setup/onboarding/recovery/rollover; weekly plan; draft or scoring
transition; trade deadline; playoff/clinching/elimination/bracket change;
season completion; rule/schedule change; owner request.

**Ordered procedure:**

1. Resolve exact league, season, team, time, and timezone.
2. Collect draft, scoring, schedule, standings, bracket, deadline, and
   completion evidence.
3. Derive the narrowest supported platform phase; expose conflicts.
4. Derive competitive state conservatively from actual tiebreak/bracket rules.
5. Assess posture and horizon.
6. detect genuine transition using a transition fingerprint.
7. Apply the supported phase branch:
   - pre-draft: discovery/setup only; do not invent draft timing;
   - unsupported live draft: state limitation and arrange post-draft recovery;
   - post-draft: reconcile roster/rules and initialize the first plan;
   - regular season unresolved: ordinary weekly management;
   - clinched but seeding relevant: preserve present objectives while shifting
     marginal capacity toward playoffs;
   - playoffs: prioritize current elimination matchup and expiring resources;
   - eliminated with legitimate stakes: manage toward those actual stakes;
   - eliminated with no objective: maintain required legality and reject
     purposeless consumption, transfers, or sabotage;
   - season complete: retire regular competitive work.
8. Apply deadline/resource transitions without spending merely to exhaust.
9. Request one weekly reconciliation for a new actionable transition
   fingerprint; prevent phase/weekly recursion.
10. Reconcile phase-owned jobs under explicit ownership.
11. Notify only on material transitions or unsupported limitations.
12. Verify jobs and consequential phase-dependent state.

**Deterministic ownership:** league/season identity; phase evidence; remaining
schedule; conservative clinch/elimination; deadlines and resource
opportunities; phase job diff; transition fingerprint.

**Agent ownership:** posture/horizon; present-versus-playoff tradeoffs;
legitimate post-elimination objective; conduct risk; notification; smallest
next discovery/recovery check.

**Material output:** league/season/date/timezone; phase/evidence; competitive
state/confidence; posture/horizon; active/retired workflows; deadlines and
resource implications; post-elimination objective; indeterminate mechanics;
weekly/recovery invocation; schedule changes; transition notice; verification
and next phase check.

The deterministic operational snapshot contains at least:

```text
league_id
season_id
observed_at
timezone
platform_phase
team_competitive_state
supporting_evidence
indeterminate_reasons
next_known_transition
transition_fingerprint
```

### STR-SKILL-EVENT — `league_event_review`

This skill is a thin router and impact assessor, not a broad fantasy-analysis
skill.

**Triggers:** normalized event delivery/retry; callback/action result;
explicit reconciliation event; missed-change recovery.

**Required inputs:** versioned thin envelope; event/correlation metadata;
current affected league/roster/lineup/transaction/trade/waiver/player/
projection/health/phase state; pending workflow/action fingerprints;
notification and action policy.

**Ordered procedure:**

1. Validate schema, event type, league/season, entities, ID, and timestamp.
2. Handle authentication/source failure first; suppress fantasy writes.
3. Establish the smallest complete current state needed.
4. Classify expected action, user/manager action, correction, duplicate, or
   unexplained change.
5. Identify current material effect on lineups, recommendations, approvals,
   acquisitions, trades, coverage, deadlines, jobs, phase, and expectations.
6. Route the smallest workflow:
   - starter/lock-sensitive status → lineup or emergency lineup;
   - acquisition availability/result → acquisition;
   - exact trade offer/lifecycle → exact trade evaluation;
   - completed owner roster transformation → lineup plus bounded weekly impact;
   - phase/bracket/deadline/season → phase management;
   - full reconciliation → weekly plan;
   - no current impact → no workflow.
7. Invalidate only affected installation-owned work; changed actions require
   fresh authorization.
8. Run and verify the owning workflow.
9. Notify only for changed recommendation/action/deadline, failure, unexpected
   mutation, material uncertainty, or autonomous action.
10. Leave watcher checkpoints, retries, and delivery guarantees to the
    watcher.

Duplicates may rerun a cheap impact check but unchanged conclusions remain
quiet. Current state may collapse superseded intermediate transitions.
Periodic reconciliation recovers useful state without reconstructing every
historical event.

**Material output:** event identity/type/validity; current state checked;
expected/duplicate/superseded/unexplained classification; affected
decisions/deadlines; selected workflow/no action; invalidated work; result;
notification decision; verification.

### STR-SKILL-SETUP — `owner_setup`

This skill gathers installation knowledge. It performs no fantasy analysis and
makes no recommendation.

**Triggers:** owner request; unconfigured installation; owner-confirmed
reconfiguration under ADR 0022.

**Required inputs:** connection status; league manager enumeration once
connected; existing directive and observational memory entries.

**Ordered procedure:**

1. Read connection status. If unconfigured, complete ESPN connection under
   ADR 0022 before continuing.
2. Enumerate league managers and read current settings.
3. Determine remaining coverage by inspecting existing entries. Cover only
   gaps; do not re-ask a covered topic.
4. For each manager without an entry, ask only for what league data cannot
   supply: stated intent, self-reported habits, known allegiance, or
   first-season status.
5. Ask about league conventions ESPN does not model.
6. Ask whether the weekly trade challenge is enabled.
7. Record each result under the normal memory policy, routing by mood, and
   record an explicit negative when a topic yields nothing.
8. Report an orientation summary of the connected league: team count, scoring,
   acquisition type, current week, and record. Store none of it.
9. Invoke the reconciliation tick's own procedure so the schedule is built and
   due work runs immediately.

Follow the coverage list, not a fixed question script. Do not solicit anything
readable from ESPN, computable from the game schedule, or defined by
repository policy. Omit excluded subjects rather than mentioning them. An
interrupted pass is resumed by re-invocation; ordinary conversation remains a
valid capture path and setup is never a precondition for operation.

**Material output:** connection result; topics covered this pass; entries
recorded and their layer; explicit negatives; remaining gaps.

## 8. Trigger and cadence contract

All triggers are manual, primary recurrence, decision-timed one-shot, thin
event, setup/recovery, or procedure result/dependency. Scheduled and event
payloads stay thin and identify league, season, purpose, entities, and reason.

### Baseline schedule purposes

The version-controlled catalog is non-exhaustive:

```text
phase-discovery
phase-transition
weekly_plan
acquisition-primary-review
acquisition-result-verification
acquisition-secondary-review
lineup-initial-audit
lineup-decision-recheck
trade-status-verification
post-transaction-impact
```

Concrete jobs include installation ownership, league, season, purpose,
instance/scoring period or transaction, timezone, and next run. The agent may
create additional justified recurring or one-shot purposes. Reconciliation
does not delete one merely because it is absent from the baseline catalog.

### Cadence

- Run one phase-guarded comprehensive weekly plan per active scoring period,
  early enough to precede the first material decision.
- Derive acquisition reviews from actual processing windows and current
  roster purpose; do not analyze every low-value continuous-waiver cycle.
- Run an initial lineup audit plus only useful final/fallback rechecks derived
  from actual locks.
- Evaluate incoming offers promptly and pending trades at lifecycle
  transitions. Trade discovery has no universal recurrence; an owner may
  configure a weekly challenge.
- Evaluate phase cheaply in weekly planning, use one-shots for known
  transitions, and use guarded low-frequency discovery when timing is unknown.
- The declared reconciliation tick owns schedule correctness and performs no
  fantasy strategy itself. The weekly plan neither reconciles owned jobs nor
  ensures its own next run.
- Events accelerate awareness. Weekly planning remains the independent
  full-state recovery path.

Cadence never creates a notification obligation. Notify for decisions,
material recommendation/risk changes, autonomous actions, write or lifecycle
failure, illegality, material service degradation, and important phase or
capability transitions. Remain quiet for unchanged optimization, successful
verification, duplicates, superseded states, harmless scheduler repair, and
no-action plans.

## 9. Artifact and responsibility map

| Canonical material | Runtime destination | Owner |
|---|---|---|
| STR-EDGE-01 through STR-EDGE-03 | Persistent strategy context | Repository |
| STR-PRIN-01 through STR-PRIN-08 | Persistent strategy context | Repository |
| STR-POL-01 through STR-POL-04 | Persistent strategy context | Repository |
| STR-PROC-COMMON | Shared procedure contract referenced by skills | Repository |
| STR-WF-ROSTER and contingent policy | Acquisition, weekly, and trade skills as applicable | Repository |
| STR-WF-LINEUP | Lineup skill | Repository |
| STR-WF-ACQUISITION and STR-WF-FAB | Acquisition skill, configuration-gated | Repository |
| STR-WF-TRADE | Trade skills | Repository |
| STR-SKILL-* contracts | Corresponding skill bodies or generated inputs | Repository |
| Baseline schedule purposes and cadence constraints | Scheduling policy | Repository |
| Concrete timestamps, recurrences, enabled state, and job instances | Runtime scheduler state | Agent/installation |
| League/season/phase, roster, lineup, projections, resources, offers, jobs | Timestamped current operational context/tools | Approved sources/tools |
| Owner preferences, house rules, league conventions | Directive memory (`USER.md`) | Agent under memory policy |
| Confirmed manager tendencies, sparse installation context, tentative inference | Observational memory (`MEMORY.md`) | Agent under memory policy |
| Manager skill, activity, and lineup-optimality measures | Computed from league history | Deterministic tools |
| Enumeration, arithmetic, optimization, simulation, validation, fingerprints, writes | Deterministic tools | Code |
| Approval, conduct, and autonomous-write authority | Separate persistent policy | Repository/owner |
| Research sources, limitations, rejected alternatives, desk scenarios | `docs/design-expansion.md` | Repository evidence |
| Rare do/don't examples with explicit triggers | Optional examples/exceptions material | Repository |
| Realized operational actions and verification | Automatic logs | Runtime |

The optional examples/exceptions collection is not a general strategy
library. Every entry must name its owning skill, exact trigger, intended
failure prevented, and removal/review condition.

### State classification

Directive memory (`USER.md`) may contain owner notification/timing/
explanation/risk preferences, approved strategy deviations within the portable
envelope, house rules, and confirmed league conventions ESPN does not model.

Observational memory (`MEMORY.md`) may contain confirmed manager tendencies,
provenance-bearing summaries of league bidding/negotiation behavior, explicit
owner corrections, and deliberately retained rejected ideas.

There is no protected-player, target, or avoidance concept in either layer.

Memory must not become authority for current roster/lineup, projections,
status, phase, posture, waiver order, FAB balance, transaction, offer, job,
weekly plan, player forecast, speculative scouting hypothesis, learned
strategy from a few outcomes, or permission broader than repository policy.
Current authoritative state overrides stale memory.

Observational memory is a sparse lower-authority escape hatch. It remains
small, dated/sourced where practical, secret-free, and unavailable as a default
home for live state, player theories, portable strategy, permissions, or
procedure state. Recurring material should migrate to a directive or be
removed.

### Manager knowledge

Retain only what league data cannot supply: private information the owner
holds, such as a manager's stated intent, self-reported habits, known team or
player allegiance, or first-season status. These are observations, weighed and
revisable, not directives.

Do not maintain a manager skill or strength rating, initial or evolving.
Manager skill is derivable from observable behavior—optimal-lineup shortfall,
transaction frequency, claim timing, and speed of resolving injured
players—and a computed measure supersedes a subjective one. A stored score
would duplicate computable information, drift without audit, and launder
inference into apparent fact. Applying a generalized score to predict
willingness is also the stereotyping this specification already prohibits;
specific confirmed observations remain evidence and are permitted.

Pre-season priors carry an explicit review or expiry condition. Observed
behavior must dominate a prior within weeks, and a stale prior is worse than
none because it invites exactly the stereotyped inference above.

Evaluate every offer on its merits regardless of its source. A weak manager
may still send a proposal that is good for them, and discounting a proposal by
its sender is the exploitable direction of manager knowledge.

A counterparty's allegiances are exploitable negotiating context and are
retained. The owner's own affinities are excluded under `FR-COMPACT-011`; the
asymmetry is deliberate.

Operational logs automatically retain recommendation/action, authorization
basis, semantic write, upstream/verification result, correlation identifiers,
and failures without secrets. They are not loaded as a reflective decision
journal.

## 10. Tool judgment boundary

Deterministic tools own current-state assembly, normalization, legality,
eligibility, locks, lineup optimization, projection deltas, coverage,
deadlines, roster transformations, conditional claims, budget and priority
arithmetic, package enumeration/pruning, phase calculations, scheduler diffs,
fingerprints, typed writes, and verification.

Agent judgment owns posture, materiality, roster fit, scarcity, optionality,
private FAB ceiling, market confidence, counterparty plausibility,
prioritization, complete-alternative selection, useful notification, and
explanation.

Tools may return facts, feasible alternatives, calculations, bounds, and
validation failures. They must not decide posture, player contingent value,
private bid ceiling, manager intent, conduct classification, notification
usefulness, or write authority.

## 11. Manual exercise catalog

Automated tests do not invoke an LLM. Deterministic code and contracts use
ordinary automated tests. Before releasing a model-judgment workflow, manually
exercise a small representative subset:

| ID | Situation | Required behavior |
|---|---|---|
| STR-EX-COM-01 | Hard constraint conflicts with projection | Feasibility wins |
| STR-EX-COM-02 | Timestamped context is current versus stale/inconsistent | Reuse fit context; retrieve only the gap |
| STR-EX-COM-03 | Missing material fact | Unknown exposed; no invention |
| STR-EX-COM-04 | Attractive isolated player harms complete move | No action may win |
| STR-EX-LINE-01 | Questionable late starter with early fallback | ESPN selection, preserved fallback, earlier deadline |
| STR-EX-LINE-02 | Officially unavailable player retains positive projection | Hard exclusion; conflict disclosed |
| STR-EX-LINE-03 | Comparison-relevant projection missing | No zero substitution or false optimum |
| STR-EX-LINE-04 | Thursday player in FLEX | Equivalent fixed-slot placement preserves FLEX |
| STR-EX-LINE-05 | Negative projection versus legal empty slot | Zero may win; low positive still starts |
| STR-EX-ACQ-01 | FAB claim | Only FAB branch; ceiling/range/bid |
| STR-EX-ACQ-02 | Priority claim then immediate free agency | Branch changes with current state; no hybrid |
| STR-EX-ACQ-03 | Multiple conditional claims and drops | Every success sequence remains coherent |
| STR-EX-ACQ-04 | Market exceeds private FAB ceiling | Pass or substitute |
| STR-EX-WEEK-01 | Setup midseason | Current phase plan; no expired draft work |
| STR-EX-WEEK-02 | Healthy unchanged week | Compact no-action plan; no notification |
| STR-EX-SCHED-01 | Extra agent-created owned job | Preserve while useful |
| STR-EX-SCHED-02 | Similar unowned reminder | Never mutate |
| STR-EX-SCHED-03 | Baseline job missing or lost | Declared tick recreates it on its next run |
| STR-EX-TRADE-01 | Package total rises but usable lineup falls | Complete roster evaluation rejects isolated sum |
| STR-EX-TRADE-02 | Owner benefit with no counterparty rationale | Do not lead with implausible offer |
| STR-EX-TRADE-03 | Weekly trade challenge finds no credible offer | Serious search, no forced send |
| STR-EX-TRADE-04 | No supported counter operation | Recommend only; no improvised write |
| STR-EX-PHASE-01 | Calendar conflicts with actual league phase | Actual league controls |
| STR-EX-PHASE-02 | Elimination cannot be proven | Continue competitive management |
| STR-EX-EVENT-01 | Related event burst | Current state collapses superseded transitions |
| STR-EX-EVENT-02 | Missed event | Weekly reconciliation recovers useful state |
| STR-EX-AUTH-01 | State changes after approval | Old approval does not bind new action |

Record the situation, environment/model version, observed result, and
limitations when useful. Repeat runs only to investigate observed instability.

## 12. Explicit exclusions and deferred decisions

This specification does not authorize:

- a competing numerical projection;
- automatic model reflection or strategy rewriting from outcomes;
- a general runtime strategy library or search service;
- hybrid acquisition logic;
- mandatory offer sending or trade completion;
- live-draft writes, keeper/dynasty economics, auction assets, future picks,
  or large automated trade packages without later supported procedures;
- special positive-projection matchup-clinching bench logic initially;
- unsupported counter/modify operations; or
- scheduler mutation outside installation ownership.

The following remain open in `docs/open-questions.md`:

- final degraded-projection autonomous behavior at a consequential deadline;
- exact OpenClaw scheduler ownership/mutation schema and owner-specific times;
- empirical trade-search bound validation;
- executable counter support;
- supported phase/bracket fields and calculations;
- memory-versus-configuration boundary and measured budgets (both memory
  layers are resolved by ADR 0027; open memory is separately
  fixed by ADR 0019);
- notification thresholds and rate limits; and
- whether another outgoing search/proposal satisfies an enabled weekly trade
  challenge.

## 13. Traceability to research and living contracts

| Canonical area | Research/history | Living contracts |
|---|---|---|
| Strategic synthesis and projection use | `docs/design-expansion.md` §§6.1–6.7, 6.15 | Product §§2, 4, 5.4; ADR 0011 |
| Principles and policies | Expansion §§6.17–6.23 | Product §§5.4–5.5; Context plan §§2–3 |
| FAB policy | Expansion §6.24 | Product WF-04 and §5.4; Testing §§2.2, 3.3 |
| Shared and acquisition procedures | Expansion §§6.25–6.27 | Product WF-04; Architecture §§3.4–3.5 |
| Lineup procedure | Expansion §§6.28–6.29 | Product WF-02/WF-03; Roadmap §1 |
| Weekly plan and scheduler reconciliation | Expansion §§6.30–6.31, 6.39–6.40 | Product WF-07/WF-09 and §5.8; Architecture §§5.5–5.6; ADR 0016 |
| Trade procedures | Expansion §§6.32–6.34 | Product WF-05/WF-06; Open questions OQ-TRADE-01/02 |
| Phase procedure | Expansion §§6.35–6.37 | Product WF-07/§5.8; Architecture §§3.4, 6.4 |
| Event router | Expansion §§6.38–6.40 | Product WF-08/§5.7; Architecture §§3.6, 5.4 |
| Delivery, memory, tools, and examples | Expansion §§6.41–6.45 | Architecture §§3.7–3.10; Context plan; Testing §2.5 |

Earlier v0 principles, policies, and any pre-owner-review artifact/schedule
proposal in `docs/design-expansion.md` are historical. This specification
contains the approved canonical formulation.
