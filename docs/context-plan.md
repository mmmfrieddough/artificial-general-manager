# Context Plan

**Status:** Living. The measured composition comes from the assembled-context
artifact that `infra/assembled-context/README.md` describes; this document
carries the intent behind it and is edited when that intent changes.

## 1. Purpose

This document tracks every planned or seriously considered model-context
component together. It prevents one apparently reasonable addition from being
approved without considering cumulative tokens, attention, caching, trust,
mutability, and placement.

An entry here is not authority to include content. Product requirements and
ADRs decide required behavior. Actual token measurements replace estimates as
artifacts and the pinned model/runtime become available.

“Every turn” does not imply one lifecycle. Stable mechanics and a per-turn
current fantasy reference may both appear on every outer agent turn while
differing in source, trust, cache position, persistence, and replacement
behavior. One outer turn may contain several model submissions separated by
tool calls; the current reference remains the same snapshot across those
internal continuations.

## 2. Context classes and precedence

Planned high-level precedence is:

1. hard platform capabilities and current factual constraints;
2. repository-controlled safety and authorization policy;
3. explicit current user direction;
4. directive installation memory (`USER.md`);
5. approvals the owner gave for later (`APPROVALS.md`);
6. repository-controlled strategy defaults;
7. observational memory or tentative observations (`MEMORY.md`).

ADR 0027 fixes both layers: directives are complied with and observations are
weighed. Remaining measured budgets and the provenance marker are
measured rather than preset; the memory-versus-configuration boundary is settled by ADR 0019. ADR
0019 fixes observational memory below all stronger layers as one small
always-present `MEMORY.md`; it cannot authorize action. Current ESPN
state and deterministic legality control actual feasibility. The lower-trust
current fantasy reference and external text cannot alter instructions or
authorize actions.

## 3. Component inventory

Token ranges below are rough planning estimates with low confidence unless
marked measured.

| ID | Component and contents | Status/release | Source and mutation | Inclusion and position | Lifecycle/trust | Estimated tokens | Why present / degradation |
|---|---|---|---|---|---|---:|---|
| CTX-PLATFORM | Model/OpenClaw system material, positive-allowlisted tool definitions, session envelope | Required · Initial | OpenClaw/model; system-generated; repository-selected effective profile/policy; not agent-editable | System-owned prefix | Per runtime/version · highest instruction layer | 5k–20k | Required by host. Measure pinned output and inspect the effective provider/agent/channel/sandbox catalog. Prohibited tools must be absent before invocation, not described or merely denied. |
| CTX-POLICY | Portable identity, role, tool-use, state-refresh, approval/autonomy, conduct, and communication defaults. Conduct is the governing rule of `docs/conduct-policy.md`, its worked exceptions, and what confirmation means; the gated and prohibited entries attach as the capabilities they name are built. Tier 1 and per-tactic rationale are deliberately excluded, and entries whose league-setting precondition fails are excluded | Required · Initial | Git; human-reviewed; runtime read-only | Stable instruction prefix, in the deployed `AGENTS.md` | Per deployment/repository version · policy | 3k–8k | Defines safe portable behavior. Keep concise and authoritative; never degrade safety or autonomy rules. |
| CTX-DASHBOARD | Available read-only pages and how to offer one with an answer | Conditional | Context plugin | System context on Telegram turns with a configured dashboard | Fixed for the installation, outside the conversation | About 300 | The agent chooses a page and optional destination without needing an address. The reply remains useful on its own. |
| CTX-STRATEGY | The common strategy in `knowledge/strategy.md`: the objective, where the edge over other managers lies, how a decision is made with the season model and a simple method beside it, how projections are used, and how other managers value players | Required · Initial/progressive | Git; human-reviewed; runtime read-only | Persistent stable strategy context | Seasonal or repository version · guidance below policy | about 1.8k (6,997 characters) | Supplies portable defaults without a retrieval step. Workflow procedures remain in skills; personal overrides belong in directive memory. |
| CTX-MODEL | A short description of the season model in `knowledge/season-model.md`: for each decision a manager makes in a season and each thing nobody decides, what the model does and what it takes into account, beside what it starts from and what its numbers mean. `docs/season-model.md` carries its guidelines | Required · Initial | Git; kept by hand and changed in the same pull request as the model; runtime read-only | In the plugin's system-context block, between the mechanics core and the strategy | Repository version · curated descriptive knowledge below policy | 0.5k to 1.1k | Lets the agent explain a model result from what the model does rather than guess (ADR 0124). The reference's season odds block and the season model tool's results no longer describe the model. |
| CTX-STRATEGY-EXAMPLES | Narrow do/don't examples and unusual exceptions | Optional · Progressive | Git; human-reviewed; runtime read-only | Read only through an explicit owning-skill trigger | Repository version · same strategy authority | Per read bounded; minimal corpus | Handles rare recurring reasoning traps without carrying a general strategy library. No generic “load if unsure” behavior. |
| CTX-MECH-FULL | Complete generic fantasy/ESPN mechanics handbook | Preferred required mode · Initial | Deterministically generated from reviewed Git modules; runtime read-only | Stable reference before history, at the head of the system prompt through the plugin's system-context contribution or under Project Context through the `bootstrap-extra-files` internal hook | Seasonal/focused updates · curated descriptive knowledge below policy | 25k–50k | Simplest and most reliable access. Use if complete-context evaluations pass. |
| CTX-MECH-CORE | Authored core extracted from every mechanics module | Fallback required mode · Initial | Same canonical modules/build as full; runtime read-only | Stable reference before history, injected the same way as full mode, alongside detail modules the workspace leaves readable rather than confined | Same version as full · curated descriptive knowledge | 8k–15k | Used only if full mode fails evaluation. Detailed modules remain available through bounded files. |
| CTX-MECH-DETAIL | Detailed mechanics modules not injected in core mode | Conditional · Initial | Reviewed Git modules installed read-only | Ordinary bounded file reads when needed | On demand within a run · same trust as handbook | Per read bounded; corpus included in full estimate | Resolve consequential detail without a service or index. Preserve unknown when files do not answer. |
| CTX-SKILL-META | Positive-allowlisted project skill names/descriptions and activation metadata | Required by host · Initial/progressive | Git plus OpenClaw; runtime read-only and repository-selected | Stable host-managed context | Per deployment · instructions | 1k–5k | Enables correct workflow discovery. Keep descriptions concise; exclude unused, bundled, plugin, workshop, and self-extension skills rather than explaining why they are unavailable. |
| CTX-SKILL-BODY | The activated skill's complete procedure and the workflow strategy it applies | Conditional · Initial/progressive | Git; runtime read-only | Loaded automatically for the relevant workflow | Per invocation · instructions below policy | 2k–8k per active skill | Supplies all routine procedure knowledge without separate strategy lookup. Do not duplicate weaker common policy. |
| CTX-HISTORY | Completed primary-session conversation history, recent verbatim tail, and low-authority compaction summary | Required by host | OpenClaw mutable state | After stable instructions/references and before current reference under ADR 0012 | Grows and compacts after completed turns · user/agent conversation; summary is not authoritative state | Variable; preserves ~30k recent tokens | Preserves immediate task/follow-up continuity. Post-turn compaction fires at the pinned release's threshold, 85% of a 272k route. No critical fact may live only here. |
| CTX-APPROVALS | Entries in force from root `APPROVALS.md`: the owner's approvals for later, concrete or standing, each in their words with what it covers, any condition, and an expiry | Required facility · Initial | Individually writable installation file the agent edits through the workspace-scoped tools; outside the bootstrap set, so the context plugin reads it each turn | Appended to the system context every turn by the context plugin, entries past or without a readable expiry left out, and `None.` when nothing is in force | Persistent until spent, expired, or withdrawn; the one installation file that adds authority, below current explicit direction and directives (ADR 0101) | Small; grows with what the owner grants | Lets an approval outlive compaction and reach whichever turn acts on it. Losing it costs a question, never an unapproved write. |
| CTX-DIRECTIVE-MEM | Root `USER.md`: imperative owner directives covering preferences and league conventions ESPN does not model | Required facility · Initial | Individually writable OpenClaw installation file using the built-in user-model format; `observed:` date and `active`/`superseded` status; superseded in place | Normal embedded-runtime bootstrap under its own smaller budget | Persistent installation-specific instructions complied with rather than weighed; authority below current explicit direction and repository safety | Measured, not preset | Personalizes the portable baseline. No predefined headings or typed fields; the entry format is the schema. Never restates a setting ESPN enforces. Values a deterministic component reads are configuration, not memory. |
| CTX-OPEN-MEM | One curated root `MEMORY.md` for declarative observations, manager tendencies, and tentative inference that does not justify a directive | Required facility · Initial; workflow use optional | Individually writable OpenClaw installation file; written by the agent through the workspace-scoped tools; pre-compaction flush, dated, session, and dreaming memory all absent | Normal embedded-runtime bootstrap with the stable prefix; present when nonempty on every turn, scheduled jobs and the reconciliation wake included, since they arrive as ordinary main-session turns | Persistent, low-authority, potentially stale, and non-authorizing; below current direction, directive memory, policy, and authoritative state | Measured, not preset | Supports sparse on-the-fly notes such as watching for a type of opportunity. It is not a log or a home for current facts, raw external text, exact approvals, pending actions, or required workflow state. Read before edit; retire duplicates/stale notes; promote action-sensitive facts to `USER.md`; distinguish owner-stated from agent-inferred provenance. |
| CTX-CURRENT | Replaceable current fantasy reference, with the contents `docs/product-spec.md` §5.4.1 lists | Required · Initial/progressive | The recorder's history, read and deterministically rendered whenever it changes, ahead of the turn, with no source asked for anything; system-generated; sources may continue updating independently | At the end of the system prompt, after the approvals in force and ahead of the conversation history | Replaced before each outer turn; immutable across its internal model/tool continuations · lower-trust attributed facts/data | 12k to 35k placeholder | Provides discovery and orientation before reasoning without the turn waiting for a render. Current inactive rows may include offensive, defensive, and special-teams players but are scoped to upcoming/current games and disappear from current presentation afterward. Timestamped healthy fields may satisfy a workflow freshness need; ESPN Fantasy MCP or Fantasy Data MCP fills absent, stale, inconsistent, degraded, overly coarse, or mid-turn-changed source gaps. Replacement is per outer turn rather than per model call: the `before_prompt_build` hook fires once and every submission of that turn carries the same block. |
| CTX-TRIGGER | Latest user message, schedule/event/callback input, normalized current time | Required | Runtime/user/system-generated | Final volatile suffix | Per turn · mixed trust; event/source text delimited | 0.1k–10k typical | Defines the current task and time. Bound event payloads and tool results rather than truncating user intent silently. |
| CTX-TOOL-RESULTS | Bounded ESPN Fantasy, Fantasy Data, or Fantasy Tools responses requested during the turn | Conditional | Approved integrations; system-generated | Appended during current inference | Per tool call · attributed data below policy | Per schema bounds TBD | Supplies workflow-specific current facts/calculations. Every source fact in CTX-CURRENT remains independently retrievable through one of the two data MCPs. Enforce output limits and canonical state reloads. |

### 3.1 Measured block sizes within CTX-CURRENT

The `CTX-CURRENT` total remains a placeholder, but individual blocks can be
measured once their source and rendering shape are fixed. Figures here are
character counts from real payloads with tokens estimated at 3.7 characters
per token; they are replaced by tokenizer measurements from the pinned model
under the step-1 requirement below.

| Block | Rendered shape | Lines | Characters | Est. tokens |
|---|---|---:|---:|---:|
| Headlines, 10 items | Headline, team, tagged athletes, and a 140-character description on a second line | 20 | 2,317 | ~630 |
| Headlines, 10 items | Headline, team, and tagged athletes only | 10 | 1,088 | ~290 |
| Every ESPN Fantasy block, 4-team league | League configuration, standings, a 16-player roster carrying each player's game, eligibility, projection and recent results, the matchup period, outstanding transactions, run time, and source health | 51 | 4,946 | ~1,340 |

Measured August 1, 2026 from ESPN's general NFL news endpoint. Mean headline
length was 58 characters and mean full description length 122. The NFL-only
address the block reads writes longer ones: on October 4, 2026, half of its top
50 ran past 140 characters and the longest reached 250, and a 140-character cut
broke player names and dropped the source a report was attributed to. The
block therefore cuts descriptions at 260 characters, which carries every one
observed whole; the block rendered at 3,019 characters that day. Ten
items is the cap.

The two-line form is the default. It roughly doubles the cost for the
description text, which is where the role or availability fact usually sits —
a headline alone frequently names a player and an event without saying what
happened. Should the block need to shrink, dropping to the headline-only form
recovers about 340 tokens and is preferred over reducing the item count, since
fewer items degrades the ranking coverage that is the block's whole rationale.

Both figures are small against any plausible `CTX-CURRENT` total, so headline
cost is not a reason to decline the block. Its yield is the open question, not
its size.

Measured September 3, 2026 by rendering the bound test league, which fields
four teams and a sixteen-player roster. The roster block is most of the
figure and does not grow with league size; standings and the remaining
fantasy schedule do, so a ten-team league adds roughly six standings lines.
The figure predates most of the target reference.

## 4. Aggregate planning configurations

These totals are deliberately rough and exclude variable conversation history,
the latest trigger, and tool results.

| Configuration | Included planning components | Rough fixed-context estimate |
|---|---|---:|
| Initial preferred full mode | Platform + policy + persistent common strategy + active skill + full mechanics + skill metadata + both curated memory layers + current reference | 56k–153k |
| Initial core fallback | Platform + policy + persistent common strategy + active skill + mechanics core + skill metadata + both curated memory layers + current reference | 39k–118k |

Memory estimates reflect ADR 0027's two always-present curated files. Their
budgets are measured rather than preset, so these totals move once the
owner-interview seed exists. Both remain visible so the handbook is not
evaluated in a vacuum.

Total bootstrap injection is separately capped, and files exceeding budget are
truncated in the injected copy while the file on disk stays intact. At the
pinned release the injected copy announces the cut rather than hiding it, under
a warning setting that defaults on
(`docs/archive/openclaw-assembled-context-and-route-budget.md` §4). The caps
therefore bound the sum of policy, mechanics, and both memory layers, and must
be pinned and asserted rather than discovered.

Before selecting a runtime mode:

1. replace estimates with tokenizer measurements from the pinned model;
2. inspect the actual OpenClaw-assembled context and effective direct tool,
   plugin, and skill catalogs, proving prohibited capabilities are absent.
   the deployment must produce the artifact that makes this possible, and which
   mechanism produces it is open,
   and a build-side reconstruction does not answer it, since the failures
   worth catching here are ones only the sent request reveals;
3. record the native model window separately from the live route's effective
   active budget and measure the post-compaction fixed baseline;
4. test realistic long-history, large-league, and representative
   single-workflow growth from that baseline;
5. verify that the release's own reserve leaves useful next-task headroom
   without compacting after nearly every ordinary exchange;
6. measure cache reuse, latency, compaction frequency, and cost where
   observable;
7. evaluate retrieval-free full mode and core-plus-file mode for mechanics
   accuracy, distant-rule attention, and workflow behavior; and
8. record the selected mode, evidence, and review date here.

## 5. Rejected candidates

The retained field contract is `docs/product-spec.md` §5.4.1, and the rule form
of each rejection below is a bullet in `docs/product-spec.md` §7. This section
records the enumeration and the reasoning, so that a future discussion does not
restart from the original wishlist. Nothing here is content for the agent's
runtime reference.

### 5.1 Projection-building football data

Rejected:

- momentum, scoring/defensive efficiency, offensive identity, tendencies,
  pressure/coverage rates, fantasy points allowed, and power rankings;
- player snaps, routes, carries, targets, shares, air yards, red-zone work,
  alignment, rotations, game-script usage, and with/without splits;
- player box-score game logs beyond recent league-scored fantasy points,
  efficiency, expected touchdowns, regression measures, splits, and
  opponent-adjusted production;
- NFL past, remaining, playoff, and position-specific strength of schedule;
- routine weather, venue/roof/surface effects, travel, rest, betting lines,
  totals, movement, and referee tendencies; and
- kicker and D/ST construction inputs.

Reason: these fields primarily exist to construct or adjust a numerical player
forecast, which is work for a tested model and not for the agent's reasoning
(ADR 0192), so retaining them would consume attention and encourage
double-counting.

This does not reject fantasy-league strength of schedule, which is a
league-relative calculation based on opponents' actual fantasy-team scoring.

### 5.2 Competing forecasts and public market signals

Rejected:

- external projection ensembles under the currently investigated source set;
- weekly, rest-of-season, dynasty, or keeper rankings from outside sources;
- ownership/start percentages and add/drop trends from outside ESPN, ADP,
  trade-value charts, public waiver/FAAB recommendations, and market movement.
  ESPN's own ownership figures are admitted under ADR 0074 as evidence about
  managers;
- sportsbook player props; and
- algebraic conversion of rankings or incomplete standard/PPR totals.

Reason: no outside source met the complete free, authorized, stable, timely,
exact-scoring, adequately covered, and demonstrably additive bar, and as
evidence about a player, popularity signals bring scoring mismatch and crowd
bias that ESPN's own values do not. This is about what the agent reads. A
source can still be the input of a forecast it improves (ADR 0192).

ESPN's own usable league-applied rest-of-season projection remains conditional
planned workflow data; it is not an external competing source.

### 5.3 Historical projection analysis

Rejected:

- historical weekly player projections;
- historical projected fantasy-team totals;
- projection-versus-actual histories; and
- overperformer and underperformer lists.

Reason: they invite the inference that past projection error should alter the
current ESPN forecast. The reference's only projection persistence is the
latest full-precision value and nullable time when a different value was first
observed.

Scope clarified August 1, 2026: this rejection is about adjusting the forecast.
It does not reach the counterparty-valuation use the strategy adds, which
compares the current projection against the season's recent actual results
already retained in the reference to locate where another manager's valuation
may have drifted. That use makes a claim about a manager rather than a player,
introduces no historical projection, and requires no new retention. Anything
needing a stored history of what ESPN projected in a past week remains
rejected.

The projection history every installation records under ADR 0114 is outside
this rejection: it enters no prompt unasked, and the agent reads it to say how
and when ESPN changed a projection, including which stats moved and how the
played game might explain them, never to alter the current forecast. The
same comparison can include the predicted effect of a pending update,
identified separately from the recorded changes.

### 5.4 Injury and availability overreach

Rejected:

- numerical injury probability from age, position, archetype, workload, or
  medical history;
- generalized recurrence labels and injury-risk scoring;
- post-return usage/performance models;
- usage with and without an absent teammate;
- detailed rehabilitation histories; and
- a dedicated lower-authority beat-reporter practice-observation feed.

Reason: ESPN operational status, the latest published official weekly practice
and game designation, current game-scoped official inactive rows when
available, optional source-reported roster/list state, and bounded attributed
availability events are sufficient for the retained behavior. Exact
reserve-return eligibility and guaranteed return timelines are not promised by
the selected sources. The rejected fields would require a medical-risk or
opportunity model the product has not approved.

Age, career year, and draft year may still appear only in an applicable
keeper/dynasty workflow as roster-horizon facts, not injury or weekly-point
inputs.

### 5.5 Unstructured prose and speculative knowledge

Rejected:

- LLM-generated ambient player/team summaries;
- player scouting narratives and open-ended agent hypotheses;
- full articles, long excerpts, long-form commentary, rumor aggregation, and
  trade rumors;
- revenge-game narratives, generic awards, and tiny-sample stories; and
- generalized “decisions and lessons learned” memory.

Reason: these add prompt-injection, provenance, licensing, contradiction,
expiry, hindsight, and self-reinforcement problems without an approved
consumer. The reference's activity tape and headline block carry only bounded
attributed facts or exact concise headlines with a current roster,
availability, or game-status use.

### 5.6 Duplicate or obvious derived views

Rejected as separate fields or blocks:

- repeated ownership/starting status outside the canonical roster-slot record;
- repeated opponent, kickoff, bye, venue, or game state outside the canonical
  game record;
- separate team schedules and player schedule copies;
- separate transaction categories for trades/releases/signings;
- separate backup chains in injury, team, and roster sections;
- same-offense exposure and quarterback-receiver stacks; and
- repeated injury/bye alerts that are outputs of one exposure calculation.

Reason: raw facts appear once. A derived value is duplicated only when it is an
approved concrete calculation that is important and not reliably obvious to
the model, with its formula and sample size visible.

## 6. Addition, reopening, and review rule

This is the single gate. It governs adding a context component, materially
expanding one, and reopening anything rejected in §5.

Every proposal must state:

- its concrete consuming behavior or continuous-orientation need;
- why current components and bounded tools/files are insufficient;
- source, trust, lifecycle, mutation authority, and conflict precedence;
- authority, freshness, missing, cached, and conflict semantics;
- estimated and then measured tokens;
- prompt position and cache behavior;
- deterministic selection/degradation rules;
- automatic delivery path for ordinary strategy, or an explicit owning-skill
  trigger for optional example/exception material;
- privacy and prompt-injection exposure;
- tests for whatever deterministic logic it introduces; and
- what existing context can be removed or narrowed.

A proposal that introduces an external data source, or reopens a §5 rejection,
must additionally state:

- a feasible, authorized, and reliable source;
- evidence the behavior adds value under ADR 0192;
- bounded canonical schema and retention;
- security and licensing review; and
- product approval plus the corresponding architecture and test changes.

Review this inventory whenever a component materially changes and during the
preseason mechanics/context audit. Do not treat nominal model context-window
size as proof that additional permanent context is harmless. Reject a general
strategy-library or “load if unsure” category unless a demonstrated failure
cannot be solved through persistent context, skills, or bounded tools.

The §3 inventory states intent; nothing in it has been compared against
reality, and its token figures say so. The comparison is what the assembled-context
artifact exists for: a deploy that changes context composition emits the
assembled context, `docs/testing-strategy.md` §2.5 asserts the mechanical
invariants against it, and reading it for coherence is the review this section
calls for. The trigger is that deploy rather than an interval — a recurring
audit nothing schedules is one nobody performs, and the deploy is already the
moment composition changed.
