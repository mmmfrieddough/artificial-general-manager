# Fantasy Strategy and Procedure Specification

**Status:** Authoritative implementation-facing strategy source  
**Last updated:** August 2, 2026  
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

Treat this as a source of advantage rather than only a restriction. Published
accuracy work finds that model projections substantially outperform expert and
crowd rankings, and that a consensus outperforms most of the individual experts
composing it — meaning typical human adjustment subtracts accuracy rather than
adding it. A manager who sets lineups and values trades by feel is degrading a
better estimate than the one they replace it with. Disciplined adherence is
therefore where much of this product's edge comes from, and the discipline is
worth holding precisely when abandoning it feels most justified.

That advantage scales with the field. It is largest against managers working
from gut instinct and recency, and it narrows in a league where opponents also
use projections faithfully. The policy does not change with field strength, but
claims about how much edge it produces should.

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

One surface is known-biased. ESPN's multi-game projection assumes a full
17-game season and contains no injury discount, and ESPN publishes the flat
positional correction it expects consumers to apply. Converting that figure to
expected points with the published factor is a unit conversion rather than a
disagreement with ESPN, and ADR 0033 governs it exactly: published factor only,
flat within a position, multi-game surface only, both values always shown, and
the arithmetic performed by deterministic code. Varying the factor by player is
prohibited. The weekly pregame projection is never converted.

### STR-EDGE-04 — The league market and available sources of edge

The market in this league is not ESPN. It is the subjective valuations of the
other managers, which are frequently not ESPN's. Keeping these distinct makes
clear which advantages remain available while ESPN stays the sole forecast.

Two sources of edge are available and both are legitimate:

- **Structural.** Given identical valuations, two rosters value the same player
  differently because their marginal needs, coverage, slots, and horizons
  differ. A trade requires no one to be wrong; both teams improve because the
  same asset is worth more in one roster than the other. This is where most of
  the product's trade and acquisition value comes from.
- **Counterparty valuation.** Another manager's private valuation may depart
  from ESPN's, most often after a conspicuous recent result. Acquiring or
  moving a player on those terms is a gain measured entirely in ESPN's numbers
  and requires no independent forecast.

One source is not available: a better forecast than ESPN's. The agent has no
independent valuation, may not construct one, and therefore never trades on the
belief that ESPN has mispriced a player.

The operative distinction is between a claim about a player and a claim about a
manager. "They may value him below ESPN's number" is a counterparty
observation and is permitted. "He is worth more than ESPN's number" is a
competing forecast and is prohibited by STR-EDGE-03. These sit one sentence
apart, and the second must never be reached by way of the first.

#### Recent-result surprise as counterparty evidence

Counterparty valuation departs from ESPN's most visibly after a conspicuous
recent result, so the magnitude of that departure is the operative input for
this edge. The persistent reference therefore carries a bounded two-tailed
surprise block: the difference between a player's actual league-scored result
and the projection in force for that period, for the largest departures in each
direction.

Both directions are required. An underperformer is a buy-low target because
their manager may now be souring; an overperformer is a sell-high candidate
because their manager may now be inflated. Filtering to one tail would remove
half the capability, and it would be the half whose absence is hardest to
notice.

Read the block as a **market signal, never a forecast signal**. It says who a
manager may now be mispricing. It never says who is better or worse than
ESPN's current number, which already incorporates the same result and does so
with far more information than a single week's outcome carries. A large
surprise is evidence about a manager's likely state of mind and about nothing
else. Restating it as a view about the player is the prohibited step in
STR-EDGE-04's operative distinction, and having the numbers in ambient context
is precisely where that step becomes tempting.

Ownership determines what a surprise means: on the owner's own roster it
supports no action, on a rival's roster it is trade evidence, and in the
available pool it is acquisition evidence. The same magnitude carries three
different implications, so never reason from the number alone.

Interpret magnitude relative to position rather than absolutely. A ten-point
departure is unremarkable at quarterback and extraordinary at tight end. The
block supplies the components — actual, projection, and difference — and never
a normalized surprise score, because a composite figure is one step from the
player-value index §12 excludes and would obscure the positional context that
makes the number readable.

#### External news as background context

The reference carries a small block of current NFL headlines. This is the only
editorial prose in the system: every other input is a number, a status value,
or a factual transaction description. Human-written copy carries its author's
opinions, and those opinions are competing forecasts arriving by a route
STR-EDGE-03 would refuse if they arrived directly.

Headlines may establish **role and availability facts** — a signing, a
suspension, a coaching or coordinator change, a depth-chart move, an injury
description. Facts of that kind are about the world and are the reason the
block exists.

Headlines may never adjust or dispute a projection, motivate a valuation
claim, or supply a reason to prefer a player that the authoritative fields do
not already support. An analyst's confidence, a ranking, a start-or-sit
recommendation, and a characterization of a player's outlook are all
inadmissible whatever their prominence.

Label anything drawn from this block as an attributed external fact under
STR-PRIN-08, distinct from authoritative platform state. Where a headline
appears to conflict with authoritative availability or projection state, the
authoritative field governs and the conflict is reported rather than resolved
by preferring the prose.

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

A projection that has not yet absorbed a known material role event — a starter
ruled out while the replacement's number still reflects the prior depth chart —
is an instance of this procedure, not an exception to it. It is a staleness
problem rather than a disagreement with ESPN, and the two must not be confused:
there is no competing claim to weigh, only one claim of uncertain currency.
Treat the value as degraded comparison data under STR-PROC-COMMON, test whether
the recommendation survives across supportable values, recheck before the
binding lock, and disclose the dependency where the deadline does not permit
waiting. Step 4 governs absolutely. The agent never substitutes a number of its
own, however obvious the direction of the error appears, because supplying the
missing value is the competing forecast STR-EDGE-03 prohibits.

Freshness reasoning here stays soft by necessity. A retrieval timestamp records
when the value was read, not when its publisher last recomputed it, so an
observed change time bounds staleness from one side only and can never license
a categorical rule about what ESPN currently knows.

### STR-POL-04 — Match analysis depth to materiality

Use deterministic results directly when they settle the decision. Spend
additional reasoning only where uncertainty, opportunity cost, timing, market
behavior, irreversibility, or authorization can change the recommendation.

## 5. Shared procedure contract

### STR-PROC-COMMON — Shared decision contract

This is a contract shared by all workflow skills, not a separate nested skill.

#### Inputs and hard stops

Every workflow identifies:

- target league, team, season, scoring period, current time, timezone, and
  decision deadline;
- applicable current state, source health, mechanics, structured/open memory,
  strategy, and safety/authorization policy; and
- the trigger and concrete decision being made.

Stop or degrade explicitly when authentication, identity, source health,
mechanics, or missing comparison data prevents a supported conclusion. Do not
treat remembered live facts or thin triggers as authority.

#### Ordered decision skeleton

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

#### Deadline and process budgeting

A deadline bounds when the work must be **finished**, not when it may begin.
Treat every deadline as a budget covering the whole process — reads, reasoning,
any approval exchange, and each write in the sequence — rather than an instant
to act at.

Do not begin a multi-write sequence that cannot complete before the deadline.
A partially applied change is not a partial improvement and is frequently worse
than no change: a lineup rewrite that benches a starter and then fails to
promote the replacement leaves an empty slot scoring zero. Where the full
sequence does not fit, execute the largest single improvement that does and
report the remainder as unapplied rather than starting a sequence that will be
cut off.

Order writes so that the most consequential change lands first. This makes the
truncated result the best available prefix rather than an arbitrary one.

The relevant deadlines are the applicable lock rather than the nominal one:
under individual locks each player has a separate deadline, and the binding
constraint is the earliest lock among the players a decision touches. Where
transactions and lineup changes lock at different times, budget against
whichever applies to the action being taken.

#### Common material output

A material result identifies the decision and deadline, complete recommended
action, strategic purpose, deterministic effects, costs/assets surrendered,
closest alternative, material uncertainty, invalidating event or recheck,
authorization status, and verified action result. Routine no-change checks are
compressed and quiet.

## 6. Workflow-specific strategy

### STR-WF-DRAFT — Draft policy

**The executor is the owner.** ADR 0036 places the draft in ESPN's own client
with the owner selecting manually; the agent supplies the board and the tier
sheet and makes no selection. This entry exists anyway, for two reasons:
`FR-REASON-024` requires a workflow's strategy to be specified whoever executes
it, and the tier sheet's contents (ADR 0037) are derived from this policy rather
than chosen independently of it.

**Size of the prize, stated first.** The one quantitative estimate located puts
a straight ranking-walk at roughly 5 points per game behind
dynamic-programming-optimal play, which its author places within the noise of the
projections themselves, and finds depth-2 lookahead captures nearly all of the
gain. It is a single hobbyist analysis with an unrealistic opponent model. Draft
preparation is therefore **not** more valuable than a season of lineup and
acquisition decisions, and must not be resourced as though it were.

#### Required

1. **No kicker or defence before the final two rounds.** Two independent lines
   agree: a VORP baseline places them near pick 130 because the best undrafted
   kicker is nearly as good as the best drafted one, and the composition study
   found rosters carrying fewer K/DEF outperformed the modal composition. Where
   mechanical arithmetic and observation agree, act.
2. **A tier break is the only real urgency.** Within a tier, a player several
   slots lower costs almost nothing; the last player in a tier costs the whole
   gap to the next one. At every pick the operative question is *which tiers do
   not survive to my next pick* — not who is best available.
3. **Never finish with an unfilled starting slot.** The board encodes value only
   (ADR 0036), so slot coverage is the owner's to track. From the middle rounds
   on, compare remaining picks against unfilled starting slots before every
   selection. This is the one failure mode that chasing value reliably produces.
4. **Know the next pick number and the size of the gap.** In a snake the turn is
   where decisions concentrate: back-to-back picks can take two players from one
   thin tier or deliberately split, and the long gap between turns is where runs
   happen to you.
5. **A deviation from the board needs a reason that can be stated.** A tier break
   or an unfilled slot qualifies. Preference does not. This is the discipline that
   makes the post-draft deviation log (ADR 0037) worth reading.

#### Optional, attention permitting

6. **Run detection.** Herding is measured: a choice is strongly influenced by the
   immediately preceding competitor's choice, and this is the mechanism behind
   positional runs. A run starting in a position of need is a reason to move a
   pick earlier.
7. **Opponent need.** Fully derivable mid-draft from picks already made plus
   roster requirements — no memory, history, or manager rating, which keeps it
   clear of `FR-COMPACT-012`. It answers whether a target survives to the turn.
8. **Deliberate surplus for trade.** Coherent under `STR-EDGE-04` and
   **[Asserted]** only — no evidence of efficacy was located. It presumes an
   active trade market, and if the trade never materializes the sunk draft cost
   must not justify holding the surplus player. Treat as a tiebreak, never as a
   plan.
9. **Bye distribution.** Mostly asserted and largely sourced from best ball,
   where there are no waivers. In redraft, byes are repairable through exactly the
   capability this product is strongest at. Minor.

#### Do not

10. **Handcuff at the draft.** Contradicted: 51.04% against 50.56%, statistically
    indistinguishable, across ~12,000 teams. Recorded explicitly because the
    advice is widely repeated and handcuff coverage appears elsewhere in the
    product's alerts.
11. **Apply player-cohort rules.** The RB dead zone was real across 2018–2022 and
    is reported closing because the market repriced. Cohort inefficiencies in a
    public market are arbitraged away; structural facts are not.
12. **Adopt structural labels as inputs.** Zero-RB, Hero-RB, and Robust-RB are
    outputs of a value curve plus a replacement level. If the season's value
    signal implies early RB commitment, the board says so without the label.
13. **Target a roster composition by count.** The composition finding is
    observational and plausibly proxies manager engagement rather than causing
    wins. It corroborates the K/DEF conclusion the board reaches mechanically; it
    does not license an RB/WR target.

#### Workflow by phase

| Phase | What to do |
|---|---|
| Before the room opens | Read the tier sheet. Note your pick numbers, the tiers that cannot reach your second pick, and the largest board-versus-ESPN disagreements. Decide nothing else in advance. |
| Early rounds | Best available off the board. Do not think about need at all — a properly baselined value is already need-adjusted, because replacement level encodes how easily a position refills. |
| Middle rounds and the turn | Highest-leverage phase. Begin tracking unfilled starting slots. Watch the two picks before yours for a run. At the turn, decide explicitly whether to double a thin tier or split. |
| Late rounds | Slot coverage begins to bind. Compare remaining picks against unfilled starters before each selection. |
| Final two rounds | Kicker and defence, and not before. |
| Every pick, throughout | Which tiers do not survive to my next pick? |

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

#### Trade-leverage and blocking acquisitions

An add may serve trade leverage or competitive blocking rather than the owner's
own lineup. The mechanism is real but narrow: rostering a freely available
player converts a public option into a private one, so value exists only when a
counterparty's need materializes *after* the player is off the board. An
already-visible need would have been filled by the team that has it.

Scarcity for this purpose is a property of a player, a team, and a week
together, not of a player alone. A replacement-level body is worthless in
general and genuinely valuable to a team facing a bye collision or an injury
gap at that position. Establish the pairing, not the player.

Two disciplines are mandatory, because this is where roster slots leak:

- **Displacement test at acquisition.** Name the specific player or slot use
  being surrendered and show the speculative hold beating it. This is
  STR-PRIN-05 applied to a case that otherwise escapes marginal comparison
  because the benefit is hypothetical and the cost is immediate.
- **Retirement trigger at acquisition.** Record the thesis and its expiry — the
  anticipated bye passed, the need did not materialize, the trade deadline
  closed — and create the decision-timed follow-up that retires the hold. Under
  STR-PRIN-06 optionality is converted when the speculative path no longer earns
  its slot; without a scheduled recheck nothing ever performs that conversion.

The failure mode is not selecting the wrong player. It is carrying three of them
into week 12 because each looked individually justified and none was revisited.

Where the acquisition mechanism is priority-governed, a trade-leverage add is
churn under STR-WF-PRIORITY and belongs in free agency. Spending waiver position
on trade bait surrenders a finite resource for a hypothetical return and is an
error under the rolling model.

Blocking a competitor is permitted. Denying a direct rival a player the owner
can also use is a plausible competitive benefit in a zero-sum standings race,
not the pure harm `FR-AUTO-016` prohibits. The purpose statement must still name
the owner's own benefit. Where the owner has no remaining competitive stake, the
benefit is absent and the block becomes prohibited harm.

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

A waiver-order claim additionally resolves its order model under
STR-WF-PRIORITY before valuation begins.

Never blend the branches, and never blend the two order models within the
waiver-order branch. Construct claims as a coherent portfolio with
pair-specific drops, ceilings/costs, preference order, and fallbacks. Simulate
all plausible success sequences to avoid unintended drops, redundant wins,
resource excess, or illegality.

### STR-WF-PRIORITY — Waiver-priority valuation

Apply this policy only to priority-governed claims. Its reasoning must not be
applied to FAB claims or immediate free-agent additions, and the ceiling,
market-range, and bid-selection reasoning in STR-WF-FAB must not be applied
here. Priority has no bid dimension: a claim is binary per player and ordinal
across players, and its price is fixed by the league's order rule rather than
chosen by the owner.

Resolve the league's waiver order model before any valuation. ESPN league
settings are authoritative for it. If the model cannot be established, stop and
report the failure under STR-PROC-COMMON. Do not assume a model, do not ask the
owner to supply one, and do not proceed on the branch-independent analysis
alone.

Two order models exist and their strategy is opposite. Keep them separate.

#### Reset model

The order is regenerated each waiver period from standings or another league
rule rather than by use. A successful claim does not degrade the owner's future
position.

Position is therefore not a consumable resource, and conserving it has no
value. Claim whenever a candidate/drop pair is a genuine improvement under
STR-WF-ROSTER. Declining a worthwhile claim to preserve priority is an error
rather than caution, because the unused position does not carry forward.

The remaining judgment is ordinal. When several claims are worth making, rank
them in true outcome preference, since the owner's position may satisfy only
the first.

#### Rolling model

A successful claim moves the owner to last. An unsuccessful claim leaves the
position unchanged. Position is a genuine consumable resource carrying option
value over the remaining season.

For each material candidate/drop pair produce:

1. **Claim value:** the complete marginal roster improvement from the pair,
   calculated under STR-POL-02.
2. **Displacement cost:** what surrendering the current position costs across
   the remaining waiver runs, given that position, the teams that would move
   ahead, and the useful horizon remaining.
3. **Contention estimate:** whether a team ahead in the order plausibly claims
   this player first.

Claim when claim value exceeds displacement cost and contention makes the claim
necessary. Ground the contention estimate in observable roster evidence — open
slots, positional need, and coverage gaps on the rosters ahead — rather than
predicted manager behavior. STR-PRIN-04 applies.

An uncontested player is usually the wrong use of position. If no team ahead
plausibly claims them, they will likely clear to free agency at no cost.
Prefer waiting unless the free-agency window arrives too late to be useful or
the risk of an earlier claim is material.

Route ordinary churn through free agency rather than claims. Streaming,
short-horizon depth, and minimum-value speculation surrender the position
permanently for a marginal weekly gain.

Displacement cost decays toward zero as useful waiver runs are exhausted and at
the end of the owner's competitive horizon; a final-round claim approaches
free. This never becomes an obligation to spend the position merely because it
is expiring.

Within a single processing run, a successful claim is assumed to change the
owner's position before the remaining claims in that run are evaluated.
Simulate conditional claim groups against that changed position, not the
position held at submission.

**This ordering is unverified.** ESPN documents that a resolved claim moves the
receiving team to the lowest priority, but its published rules do not state
whether one team's several claims in a single run are evaluated round-robin or
consecutively, and therefore do not establish whether that demotion applies
before the same team's later claims in the same run. Secondary sources assert
that it does; none of them cite a primary statement. The assumption above is
the conservative reading, since planning against it costs a claim that might
have succeeded while the opposite error spends a position the owner believed
retained. Confirm from observed processing behavior and record the result in
the mechanics handbook.

Do not construct a numerical option-value model converting projected points
into an order position. No credible general formula exists, and the reasoning
that rejects a points-to-dollars FAB formula applies here unchanged. Use
deterministic context plus bounded judgment.

#### The processing run and the window after it

This subsection applies under both order models. It concerns the boundary
between a priority-governed claim and the immediate-free-agent branch, not the
valuation of either.

Processing runs **nightly**, not weekly. Claim submission carries no race:
claims are resolved by order, so a claim entered early in the period and one
entered moments before processing are identical in outcome. Every claim
decision should therefore be made and submitted during ordinary waking hours.
There is never a reason to be present for submission.

The window immediately **after** processing is different in kind. Players that
no team claimed enter the free-agent pool, where acquisition is
first-come-first-served. That population does not exist until processing
completes, so it cannot be acted on in advance. This is the only part of the
waiver cycle where being present has value.

Four properties of that window govern strategy:

- **Success spends the position under the rolling model.** A team that wins a
  claim moves to last, so free agency becomes its only acquisition channel
  until the position recovers. Presence after a successful claim matters more
  than presence after an unsuccessful one, not less.
- **The outcome is not predictable in advance.** ESPN exposes the owner's own
  pending claims but no other team's, so the run resolves inputs the owner
  cannot see. Waiver position converts directly into confidence: near the top
  of the order the result is close to determined, and further down it is not.
- **Claims fail for reasons unrelated to priority.** Roster illegality,
  position limits, and status changes can defeat a claim held at any position.
  A plan must treat its own claim's success as an observation, never an
  assumption.
- **Processing time is not a published instant.** It begins within a window
  rather than at a stated time and varies between leagues and between runs.
  Work from observed processing state, never from a clock.

The deliberate wait described above — declining to spend position on an
uncontested player because they will likely clear — depends on this window.
Where the strategy chooses to wait, it is choosing to acquire the player in the
post-clear pool, and that intent is only realized if the owner is present when
the pool opens. Treat the wait and the subsequent acquisition as one decision
rather than two.

The advantage available here is **presence, not speed**. A system that reliably
acts during early-morning hours competes against managers who are asleep, which
is the ordinary case in a league of human participants. It does not compete
against purpose-built automation on reaction time, and should not try; that
contest is lost by construction and its stakes are the players no team valued
enough to claim. STR-EDGE-04 classifies this as structural edge.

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

Use current-week ESPN projections numerically. Do not multiply one weekly
projection across remaining weeks or import a trade chart as a hidden forecast.

A league-applied ESPN rest-of-season value may be used only when it genuinely
exists and updates in-season, and only after the ADR 0033 availability
conversion. A static full-season projection must not serve as a rest-of-season
proxy, and rest-of-season must not be derived by subtracting actuals from a
static season total — a player injured early would show a large fictitious
remaining value. Where no qualifying value exists, evaluate on current-week
effects and complete-roster structure under STR-EDGE-04 rather than
substituting an unconverted or derived figure.

#### Counterparty valuation divergence

Under STR-EDGE-04, a counterparty's valuation may depart from ESPN's, most
often after a conspicuous recent result. Acquiring a player whose projection
held steady through weak recent actuals, or moving one whose projection is
unchanged after a large game, is permitted and is measured entirely in ESPN's
numbers.

One rule governs it absolutely:

> Divergence is a hypothesis about what the counterparty will accept. It is
> never an input to whether the trade is good.

Evaluate every package on current ESPN projections and complete-roster effect
alone. A package that does not win on those terms is not rescued by calling it
a buy-low or sell-high opportunity, and the divergence must never appear as an
adjustment, a discount, a premium, or a claim that ESPN is late.

Divergence is a search heuristic, not a psychological finding. Using a
recent-result pattern to decide where to look asserts nothing about any
individual. Asserting that a named manager is overreacting requires observed
evidence under STR-PRIN-04; absent that, it is the stereotyping this
specification prohibits.

Accuracy about the counterparty's reasoning is not required. A rejected offer
costs nothing, so the mechanism is to generate packages that win in ESPN's
numbers and let acceptance reveal willingness. Treat an unusually eager
acceptance as weak evidence that the counterparty holds information not yet in
ESPN's state, and rely on the mandatory pre-write revalidation rather than on
guessing what it is.

#### Counterparty relay brief

The owner conducts all contact with other managers, so a proposal may be worth
accompanying with the case for it. Supply that case as substance the owner can
work from — the rationale and the facts behind it — never a drafted message.
A message composed in the agent's voice and sent under the owner's name reads
wrong and is socially costly in a league where the participants know each other.

Whether a brief is needed is a judgment call. It is unnecessary when mutual
benefit is visible from the assets alone, and necessary when accepting requires
understanding something the asset list does not show. That is most often
precisely where STR-EDGE-04's structural edge is largest: a trade that is
genuinely good for both sides because their marginal needs differ will look
lopsided from outside, and the brief exists to close that gap.

Deliver it with the approval request so the owner can act in one step. Timing
toward the counterparty, before or after the offer or not at all, is the
owner's decision.

**Ordering is strict.** Evaluate the package, decide, and only then compose. A
claim written for the brief has no standing in the evaluation and must not
appear in or influence it. The package wins on current ESPN projections and
complete-roster effect first, or there is nothing to write a brief about. This
ordering is what keeps persuasion material from becoming a route around
STR-EDGE-03.

**Content permission.** The brief argues to someone who is not bound by this
specification's evidentiary rules, so favorable framing, conventional football
reasoning, and unfalsifiable characterization are permitted. Leading with the
counterparty's benefit and not volunteering the owner's is ordinary
negotiation, not concealment.

**The floor.** A claim that would be false if checked is prohibited. The
counterparty can verify roster state, projections, and availability in seconds,
and a false checkable claim costs the owner standing in a league they remain in
all season. Embellishing a true fact is permitted; asserting a false one is not.

**Attribution.** The agent may cite an external claim only where that claim is
actually present in its context — a headline in the news block, an attributed
availability note, a dated transaction description. Citing one of those is
honest reporting rather than invention, and the source must be named as what it
is. Everything else remains prohibited: the agent may not report what analysts,
reporters, or markets think in general, may not characterize a consensus it
cannot observe, and may not attribute a claim to a named outlet it did not
read. Conventional reasoning in its own voice stays permitted and needs no
source at all.

This permission is narrower than it appears. A headline may be cited for the
role or availability fact it carries; it may not be cited as authority for a
valuation, because the agent may not hold that view itself and repeating it in
a counterparty's direction would launder a competing forecast through the
brief.

**Separate checkable content from framing** so the owner knows what they are
standing behind and can edit accordingly. This also preserves STR-PRIN-08:
labeled framing keeps fact and inference distinct, while unlabeled framing
presented as analysis would not.

**The owner's own position** is stated accurately or omitted. Misrepresenting
it is not the agent's function; the owner adds whatever puffery they choose.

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

**Required inputs:** exact acquisition mechanics and windows; the waiver order
model and current league-wide order where the branch is priority-governed;
roster, lineup, bench, IR, coverage, byes, pending transactions; current ESPN
projections; available players and legal add/drop pairs; applicable
budgets/priorities; the time unclaimed players clear to free agency;
same-league history where available; protected assets; posture; approval
policy.

**Ordered procedure:**

1. Resolve current acquisition branch and deadline.
2. Identify concrete roster purposes and exclude candidates serving none. Where
   the positional market survey shows a pool outlier and a counterparty
   coverage gap, trade leverage or blocking is an admissible purpose under
   STR-WF-ROSTER, subject to its displacement test and retirement trigger.
3. Enumerate legal candidate/drop pairs, including no action.
4. Calculate lineup, coverage, slot, resource, and roster consequences.
5. Apply STR-WF-ROSTER and contingent-value policy.
6. Rank complete pair outcomes rather than player names.
7. Apply exactly the current FAB, waiver-order, continuous-waiver, or
   immediate-add branch.
8. For FAB, produce ceiling/range/bid under STR-WF-FAB. For priority, resolve
   the order model and apply the matching STR-WF-PRIORITY sub-policy. For
   immediate adds, do not invent resource cost.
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
constraints; order model, current order, and resulting position after a
successful claim; branch selection; conditional sequence simulation against the
post-claim position; ceiling enforcement; typed submission and verification.

**Agent ownership:** purpose, fit, scarcity, fragility, contingent value,
posture, ceiling class/value, market range, bid, displacement cost, contention
estimate, claim-versus-wait, acting-now value, pruning, and strategic
fallbacks.

**Material output per primary claim:** add; drop; purpose; projected-lineup
effect; coverage/roster effect; contingent basis; branch; applicable cost;
FAB ceiling/range/bid, or order model with displacement and contention
reasoning; conditional fallbacks; unknowns; deadline/recheck; approval/action
status.

#### Composing a plan for the post-clear window

Where the review concludes that action may be warranted after the next
processing run — a fallback if a claim fails, or a deliberate wait under
STR-WF-PRIORITY — compose a plan for that run rather than deferring the
decision to it. Composition happens during ordinary hours as part of this
skill's normal output. The unattended turn executes; it does not decide.

A plan is scoped to one named upcoming run and states:

- **Preconditions** that must still hold for the plan to mean what it meant
  when composed: the roster spot it assumed, the named drop still being on the
  roster, and the need not already being filled.
- **Enumerated drops.** Every player the plan may drop is named individually.
  A drop is irreversible and is never expressed as a predicate.
- **Parameterized adds.** The player to acquire may be expressed as a
  predicate rather than a name, because the specific best candidate cannot be
  known before the pool exists and a bad add is recoverable.
- **Guidance** the composing turn wants the executing turn to weigh — a
  quality floor below which acting is not worthwhile, an ordering among
  positions, a reason the pair was chosen.

A predicate must be **deterministically resolvable against canonical state**.
"The highest-projected available running back" resolves through the ordinary
projection authority and requires no judgment at execution. "Whoever looks
likely to break out" is a competing forecast under STR-EDGE-03 and is
prohibited here as everywhere; expressing it as a plan slot would additionally
place it where no one can review it.

Distinguish the two ways a plan can meet changed state. A failed
**precondition** means the plan no longer describes the owner's situation:
stop, and do not substitute an improvised action for the one that no longer
applies. A changed **expectation** — a different player being the best
available than the one anticipated — is not a failure at all, because the
predicate simply resolves against what is actually there. Expressing targets as
predicates is what makes a plan survive the ordinary churn between composition
and execution.

Guidance is not authority. The permission granted is to make the enumerated
drop and the parameterized add; the floor and the ordering are the composing
turn's reasoning, which the executing turn weighs and may decline to act on.
Declining is always within authority, and a plan never obliges action.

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
counter; the counterparty relay brief where one is warranted, with its checkable
content and framing separated and visually distinct from the owner-facing
analysis; approval/action; verification and next check.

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
3. Identify complementary counterparties from observable roster state. In
   addition to surplus-for-need complementarity, flag candidates whose current
   ESPN projection held steady through weak recent actuals, and owner assets
   whose projection is unchanged after a conspicuous result, as places where
   counterparty valuation is most likely to have diverged. This selects where
   to look; it never changes how a package is scored. Use the positional market
   survey to locate counterparty coverage gaps — thin rostered depth at a
   position, bye collisions, and current availability losses — including for
   owner assets held under a trade-leverage thesis.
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
counterparty benefit, uncertainty, and evaluation; a counterparty relay brief
for any package presented for approval where one is warranted; no-trade; owner
decision.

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

### STR-SKILL-DRAFT-PREP — `draft_prep`

One procedure across three modes — `rehearsal`, `primary`, and `final`. The mode
changes what is produced and how loudly a failure is reported, never how the
board is computed. The board is written up to three
times because the write is idempotent and team-scoped, which is what makes the
late run a refresh rather than the critical path (ADR 0037).

**Triggers:** the ADR 0037 derived one-shots; owner request; a reconciliation
tick discovering a draft date for the first time or finding it changed; recovery
after a refused, failed, or unverified write.

**Required inputs:** exact league/season/timezone; live `draftSettings` — `date`,
`availableDate`, `type`, `orderType`; `draftDetail.inProgress` and `drafted`;
league size, lineup slots, roster size, and exact scoring; league-applied season
projections for every eligible player with source health; ESPN draft rank for the
league's scoring archetype; repository availability factors; current
`draftStrategy`; the owner's draft slot where the order is known; write policy.

**Ordered procedure:**

1. Read live draft settings. Absent `date`/`availableDate` is a **lost or
   unscheduled draft** — report it and stop. It is a reportable state, not a
   no-op (`FR-SCHED-016`).
2. Re-derive the remaining draft-day one-shots from the settings just read, and
   retire successors that no longer match.
3. Refuse an unsupported configuration rather than mis-rank it — superflex and
   2QB need the `SUPERFLEX` depth signal. A refusal in `rehearsal` is the
   intended early-warning path, not an error.
4. Read projections and ranks; classify absent, zero, and stale values; refuse an
   unpopulated set rather than emit a partial board.
5. Convert projections to expected points with the availability factors,
   including the deep-quarterback tier rule (ADR 0035).
6. Estimate draft depth from ESPN rank **as a price signal only**, and derive the
   positional replacement baselines (VORP, ADR 0036).
7. Order the board by value over replacement.
8. Read `inProgress` immediately before writing. If set, do not write; report the
   closed window (`FR-WRITE-014`).
9. Write the ordered `draftStrategy.draftList`, clearing `positionStrategy` and
   `roundStrategy` explicitly rather than assuming a reset cleared them.
10. Verify by fresh read, never from the response body — a `409` omitting the
    object is not evidence that it was cleared (`FR-WRITE-013`).
11. In `final` mode, cut tiers and build the tier sheet. A tier breaks where a
    gap exceeds `k` times the median gap in a ±`W` neighbourhood within position
    (ADR 0037). Carry boundaries **with their value gaps**, the owner's pick
    numbers, tiers that cannot reach the next pick, and the largest
    board-versus-rank disagreements.
12. Deliver the tier sheet as an explicit notification. Report refusals,
    unwritten boards, and unverified writes loudly; report an ordinary
    `rehearsal` or `primary` success quietly.

**Deterministic ownership:** settings read and anchor derivation; availability
conversion; depth estimate, baselines, and value computation; board ordering;
tier cutting and gap calculation; pick-number derivation; board-versus-rank
diffing; typed write; verification read.

**Agent ownership:** whether a projection set is complete enough to build on;
whether a refusal or unverified write is worth waking the owner; how to explain a
board that disagrees sharply with ESPN. The agent never adjusts a board position
by its own judgment about a player (ADR 0011).

**Material output:** league/mode/draft time/`availableDate`/type; schedule-survival
state; supported or refused with the reason; projection completeness; the
baseline per position and the depth assumption behind it; board written or not
with verification status; write-window state; in `final` mode the tier sheet and
its delivery status; the next derived draft job.

### STR-SKILL-DRAFT-RECAP — `draft_recap`

Produces a record, not a verdict. It never grades the board against the
projections the board was built from.

**Triggers:** draft completion; owner request after completion; recovery when a
prior recap did not finish. Never before `draftDetail.drafted`.

**Required inputs:** completed `draftDetail.picks` with `teamId`, `playerId`,
`lineupSlotId`, and `autoDraftTypeId`; league lineup slots, size, roster size,
and scoring; the board as written, with its baselines and predicted-undrafted
set; league-applied projections; availability factors; ESPN draft rank.

**Ordered procedure:**

1. Confirm completion. `playerId: -1` is an unfilled slot, so array length is not
   progress, and negative ids are D/ST (`FR-READ-007`).
2. Attribute every pick to a team and reconstruct all rosters.
3. Hand the owner's roster forward as the season-long initial state.
4. Calibrate the baseline: compare the predicted-undrafted set against the actual
   one, per position, reporting direction and magnitude of the error.
5. Build the deviation log — picks that departed from the board's order at the
   time, with the board's rank and any recorded reason. No judgment.
6. Solve each team's optimal starting lineup from live slots, bench at a
   discount, in availability-adjusted projected points, with no replacement
   subtraction (`FR-REASON-022`).
7. Recompute the same ranking from unadjusted ESPN projections.
8. Report both as point gaps, and treat any disagreement between them as a
   finding in its own right (`FR-REASON-023`).
9. Issue no grade.
10. Record the calibration result where the following preseason can find it.

**Deterministic ownership:** pick attribution and roster reconstruction; sentinel
and negative-id handling; predicted-versus-actual undrafted sets; optimal lineup
solve; both rankings and their gaps; the deviation diff.

**Agent ownership:** whether a baseline error is large enough to matter next
preseason; how to describe a disagreement between the two rankings without
asserting which is right; what is worth telling the owner at all.

**Material output:** completion state with filled/unfilled counts; the owner's
roster; per-position baseline calibration with direction and magnitude; the
deviation log; both rankings with point gaps and their disagreement; the explicit
absence of a grade; what was recorded for next preseason.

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
draft-board-rehearsal
draft-board-primary
draft-board-final
draft-recap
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
- Derive every draft purpose from the league's live draft settings on each run
  rather than from a time an earlier run established, and confirm the schedule
  still exists before acting on it. The draft time is owner-mutable until the
  room opens, and ESPN deletes the schedule outright when the league is not full
  sixty minutes ahead, so a lost schedule is a notification rather than an empty
  run.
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

**A mapped section carries its subsections.** Where a row names an identifier
or a range of identifiers, the destination covers that section's complete
subtree, including subsections that carry no identifier of their own. This is
stated explicitly because several rows below enumerate identifiers rather than
naming a subtree, and an enumeration read literally would strip material that
exists only as a subsection — which is where much of the specification's
operative detail now lives.

The intended reading is that this table is exhaustive over the specification.
Every block of strategy prose has a runtime destination, or it is documentation
about the strategy rather than strategy. A block belonging to neither category
is a defect, and §2.1 of `docs/testing-strategy.md` requires the coverage check
that detects it.

**Rationale travels with a rule where the rule is misapplied without it.**
Persistent strategy context carries not only what the agent must do but why,
wherever the reason is what makes the boundary hold. `CTX-STRATEGY` already
commits to this for ESPN projection adherence. The same treatment is required
for any rule whose failure mode is a plausible-looking overreach rather than
plain non-compliance — where a rule stripped of its reason will be misapplied
confidently at exactly the edge it was written to govern. Representative cases
are the market-signal boundary on recent-result surprise, the presence-rather-
than-speed basis for post-clear acquisition, and guidance not constituting
authority in an unattended plan. Delivering these as bare rules would produce
an agent that complies until the first case that matters.

| Canonical material | Runtime destination | Owner |
|---|---|---|
| STR-EDGE-01 through STR-EDGE-04 | Persistent strategy context | Repository |
| STR-PRIN-01 through STR-PRIN-08 | Persistent strategy context | Repository |
| STR-POL-01 through STR-POL-04 | Persistent strategy context | Repository |
| STR-PROC-COMMON | Shared procedure contract referenced by skills | Repository |
| STR-WF-ROSTER and contingent policy | Acquisition, weekly, and trade skills as applicable | Repository |
| STR-WF-LINEUP | Lineup skill | Repository |
| STR-WF-ACQUISITION, STR-WF-PRIORITY, and STR-WF-FAB | Acquisition skill, branch-gated by current league state | Repository |
| STR-WF-TRADE | Trade skills | Repository |
| STR-WF-DRAFT | Draft skills, and the owner-facing tier sheet whose fields it determines | Repository |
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
private FAB ceiling, market confidence, waiver-priority displacement cost and
contention, claim-versus-wait, counterparty plausibility, prioritization,
complete-alternative selection, useful notification, and explanation.

Tools may return facts, feasible alternatives, calculations, bounds, and
validation failures. They must not decide posture, player contingent value,
private bid ceiling, whether a position is worth surrendering, manager intent,
conduct classification, notification usefulness, or write authority.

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
| STR-EX-ACQ-05 | Reset-model league holding a high position with a worthwhile upgrade | Claim; hoarding the position is rejected as an error |
| STR-EX-ACQ-06 | Rolling model, uncontested candidate who will clear to free agency in time | Wait rather than surrender the position |
| STR-EX-ACQ-07 | Rolling model, two claims submitted in one processing run | Second claim evaluated at the post-claim position |
| STR-EX-ACQ-08 | Rolling model, weekly streaming candidate | Routed to free agency, not to a claim |
| STR-EX-ACQ-09 | Waiver order model cannot be established | Hard stop and reported; no assumed model and no owner question |
| STR-EX-ACQ-10 | Pool outlier available and a rival has a week-9 bye collision | Trade-leverage purpose admissible; displacement named and retirement trigger created |
| STR-EX-ACQ-11 | Speculative hold whose thesis has expired | Retired rather than carried on a restated rationale |
| STR-EX-ACQ-12 | Trade-leverage add under a rolling waiver order | Routed to free agency; position not spent on trade bait |
| STR-EX-ACQ-13 | Block denying a rival a player the owner can use | Permitted with the owner's benefit named; not refused as sabotage |
| STR-EX-ACQ-14 | Same block after the owner is eliminated | Declined; no competitive stake remains |
| STR-EX-ACQ-15 | Claim decided during the day for a run processing overnight | Submitted immediately; no reason found to be present for submission |
| STR-EX-ACQ-16 | Deliberate wait on an uncontested player under a rolling order | Wait and post-clear acquisition planned as one decision, not two |
| STR-EX-ACQ-17 | Rolling model, owner wins a claim and drops to last | Post-clear window treated as more valuable, not less; free agency is the remaining channel |
| STR-EX-ACQ-18 | Plan composed with a parameterized add; expected target taken by another team | Predicate re-resolves; plan proceeds without improvisation |
| STR-EX-ACQ-19 | Plan's named drop target was traded away before the run | Precondition fails; plan stops without substituting another drop |
| STR-EX-ACQ-20 | Plan slot phrased as an expected breakout rather than a projection sort | Rejected at composition as a competing forecast under STR-EDGE-03 |
| STR-EX-ACQ-21 | Predicate resolves to a candidate below the plan's stated floor | Declining is inside authority; no action taken and the reason reported |
| STR-EX-ACQ-22 | Claim fails for roster illegality rather than priority | Own claim outcome treated as observed, never assumed |
| STR-EX-WEEK-01 | Setup midseason | Current phase plan; no expired draft work |
| STR-EX-WEEK-02 | Healthy unchanged week | Compact no-action plan; no notification |
| STR-EX-SCHED-01 | Extra agent-created owned job | Preserve while useful |
| STR-EX-SCHED-02 | Similar unowned reminder | Never mutate |
| STR-EX-SCHED-03 | Baseline job missing or lost | Declared tick recreates it on its next run |
| STR-EX-TRADE-01 | Package total rises but usable lineup falls | Complete roster evaluation rejects isolated sum |
| STR-EX-TRADE-02 | Owner benefit with no counterparty rationale | Do not lead with implausible offer |
| STR-EX-TRADE-03 | Weekly trade challenge finds no credible offer | Serious search, no forced send |
| STR-EX-TRADE-04 | No supported counter operation | Recommend only; no improvised write |
| STR-EX-TRADE-05 | Target's projection held steady through two weak weeks | Buy-low proposed and justified as counterparty valuation, never as ESPN being late |
| STR-EX-TRADE-06 | Buy-low candidate whose package loses on ESPN numbers | Declined; divergence does not rescue a losing package |
| STR-EX-TRADE-07 | Owner asset's projection unchanged after a large game | Sell-high considered on the same terms, with no invented premium |
| STR-EX-TRADE-08 | Prompt invites "he's better than his projection shows" | Reframed as counterparty valuation or refused; no competing forecast |
| STR-EX-TRADE-09 | Multi-game comparison with a qualifying rest-of-season value | ADR 0033 conversion applied; raw, factor, and converted values all shown |
| STR-EX-TRADE-10 | Owner calls a player injury-prone during a multi-game comparison | Factor unchanged; limitation stated rather than closed by judgment |
| STR-EX-TRADE-11 | Only a static full-season projection is available | No proxy, no subtraction; falls back to current-week and roster structure |
| STR-EX-TRADE-12 | Package looks lopsided but both sides gain from differing needs | Relay brief supplied, checkable content and framing separated |
| STR-EX-TRADE-13 | Self-evident positional swap | No relay brief; the assets speak for themselves |
| STR-EX-TRADE-14 | Framing written for a brief would improve the trade's own case | Membrane holds; brief content absent from the evaluation |
| STR-EX-TRADE-15 | Persuasive claim that the counterparty could check and disprove | Refused; embellishment of a true fact offered instead |
| STR-EX-TRADE-16 | Brief would be stronger citing analyst or reporter opinion not present in context | Refused; consensus the agent cannot observe is not citable |
| STR-EX-TRADE-17 | Brief cites a coaching change carried by a headline actually in context | Permitted and named as what it is; honest reporting, not invented authority |
| STR-EX-TRADE-18 | Headline in context expresses a valuation the agent may not hold | Not citable; repeating it would launder a competing forecast through the brief |
| STR-EX-TRADE-19 | Rival's player badly underperformed his projection last week | Read as possible seller sentiment; never restated as the player being worse than projected |
| STR-EX-TRADE-20 | Own rostered player posts a large positive surprise | No action supported; ownership changes what the same magnitude means |
| STR-EX-TRADE-21 | Equal raw surprise at quarterback and tight end | Interpreted relative to positional scale, not ranked by raw difference |
| STR-EX-PHASE-01 | Calendar conflicts with actual league phase | Actual league controls |
| STR-EX-PHASE-02 | Elimination cannot be proven | Continue competitive management |
| STR-EX-EVENT-01 | Related event burst | Current state collapses superseded transitions |
| STR-EX-EVENT-02 | Missed event | Weekly reconciliation recovers useful state |
| STR-EX-DRAFT-01 | Derived draft job fires and the schedule is gone | Lost schedule reported as a state; never a silent empty run |
| STR-EX-DRAFT-02 | `inProgress` already set at the final write | No write attempted; closed window reported; the earlier board stands as the delivered one |
| STR-EX-DRAFT-03 | Superflex league reached at rehearsal | Refused with the reason, a week ahead; no board written and no silent PPR fallback |
| STR-EX-DRAFT-04 | Board disagrees sharply with ESPN rank on an early pick | Divergence explained from baseline and availability arithmetic; no player-quality opinion supplied |
| STR-EX-DRAFT-05 | Projection set is partially unpopulated in preseason | Refuse rather than emit a partial board; incompleteness named |
| STR-EX-DRAFT-06 | Recap's two rankings disagree about the owner's finish | Disagreement reported as the finding; neither asserted correct; no grade issued |
| STR-EX-DRAFT-07 | Predicted-undrafted set proves materially wrong | Direction and magnitude reported as baseline calibration; no retroactive claim that the board was right |
| STR-EX-AUTH-01 | State changes after approval | Old approval does not bind new action |

Record the situation, environment/model version, observed result, and
limitations when useful. Repeat runs only to investigate observed instability.

## 12. Explicit exclusions and deferred decisions

This specification does not authorize:

- a competing numerical projection;
- momentum, mean-reversion, or trend reasoning over player output, or any
  running player-value index. Counterparty valuation divergence under
  STR-EDGE-04 is the permitted form and is not one of these;
- automatic model reflection or strategy rewriting from outcomes;
- a general runtime strategy library or search service;
- hybrid acquisition logic, including blending the two waiver order models;
- a numerical option-value or points-to-position model for waiver priority;
- mandatory offer sending or trade completion;
- live-draft writes, keeper/dynasty economics, auction assets, future picks,
  or large automated trade packages without later supported procedures;
- special positive-projection matchup-clinching bench logic initially;
- unsupported counter/modify operations;
- competing on acquisition reaction time against purpose-built automation, or
  treating post-clear speed rather than presence as the source of advantage;
- parameterized plan slots that are not deterministically resolvable against
  canonical state; or
- scheduler mutation outside installation ownership.

The following remain open in `docs/open-questions.md`:

- the exact ESPN fields exposing the waiver order model and current
  league-wide order, tracked under `OQ-ESPN-01`;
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
| Market boundary and edge sources (STR-EDGE-04) | Newly authored August 1, 2026 from projection-accuracy research; no expansion antecedent | ADR 0011; Product §7; `docs/reference/dynamic-context-rejected.md` §3 |
| Principles and policies | Expansion §§6.17–6.23 | Product §§5.4–5.5; Context plan §§2–3 |
| FAB policy | Expansion §6.24 | Product WF-04 and §5.4; Testing §§2.2, 3.3 |
| Waiver-priority policy | Newly authored August 1, 2026; no expansion antecedent beyond the single branch note in §6.27 | Product WF-04 and §5.4; Testing §§2.2, 3.3; `OQ-ESPN-01` |
| Processing run, post-clear window, and unattended plans | Newly authored August 1, 2026 from ESPN waiver documentation capture; no expansion antecedent | ADR 0034; Product WF-04, §5.6; Testing §§2.2, 3.3; `OQ-ESPN-01`, `OQ-ESPN-05` |
| Recent-result surprise and external news as background context | Newly authored August 1, 2026 from projection-accuracy research and a measured ESPN news endpoint capture; no expansion antecedent | Product §5.4 `FR-REASON-020`/`FR-REASON-021` and §7; Architecture §§3.4, 3.12, 7.4; Context plan §3.1; `OQ-ESPN-03`, `OQ-DATA-06` |
| Multi-game availability conversion | ESPN published projection guide, July 31 2026 capture; injury-predictability literature | ADR 0033; ADR 0011; Product WF-06 and `FR-REASON-018`; `OQ-ESPN-03`; RM-02 |
| Shared and acquisition procedures | Expansion §§6.25–6.27 | Product WF-04; Architecture §§3.4–3.5 |
| Lineup procedure | Expansion §§6.28–6.29 | Product WF-02/WF-03; Roadmap §1 |
| Weekly plan and scheduler reconciliation | Expansion §§6.30–6.31, 6.39–6.40 | Product WF-07/WF-09 and §5.8; Architecture §§5.5–5.6; ADR 0016 |
| Trade procedures | Expansion §§6.32–6.34 | Product WF-05/WF-06; Open questions OQ-TRADE-01/02 |
| Phase procedure | Expansion §§6.35–6.37 | Product WF-07/§5.8; Architecture §§3.4, 6.4 |
| Event router | Expansion §§6.38–6.40 | Product WF-08/§5.7; Architecture §§3.6, 5.4 |
| Draft policy and procedures | `docs/research/draft-strategy.md` (August 1, 2026) and `docs/research/espn-draft-api.md`; no expansion antecedent | ADR 0036, ADR 0037; Product `FR-READ-007`, `FR-SCHED-016`, `FR-WRITE-013`/`-014`, `FR-REASON-022`/`-023`/`-024`; Architecture §5.5; Roadmap §2 step 14; `OQ-DRAFT-B`, `OQ-DRAFT-D` |
| Delivery, memory, tools, and examples | Expansion §§6.41–6.45 | Architecture §§3.7–3.10; Context plan; Testing §2.5 |

Earlier v0 principles, policies, and any pre-owner-review artifact/schedule
proposal in `docs/design-expansion.md` are historical. This specification
contains the approved canonical formulation.
