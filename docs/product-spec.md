# Product Specification

**Status:** Living. Tense carries what is built and what is planned, so a
change fixes the prose it made untrue and leaves the rest alone. The code and
the shipped workspace remain authoritative for what exists.  
**Audience:** Implementers, reviewers, and operating agents  
**Strategy:** `knowledge/strategy.md`
**Conduct contract:** `docs/conduct-policy.md`

## 1. Product definition

Artificial General Manager is a personal, mobile-first fantasy football assistant for the owner's private ESPN Fantasy Football league. It combines conversational analysis, deterministic fantasy calculations, scheduled reviews, league-change monitoring, Telegram notifications, and semantic ESPN write actions.

The product is intentionally a personal game project. It should be dependable and understandable, but it does not require enterprise-grade delivery guarantees or a zero-risk approval system. The design accepts modest risk of an incorrect or missed action where avoiding that risk would add disproportionate complexity.

The repository is also a portable product baseline usable across owners and
leagues. Reusable mechanics, researched strategy, behavior, safety policy,
skills, schemas, and defaults belong in version control. Owner-, league-,
player-, manager-, season-, and situation-specific knowledge belongs in
mutable installation state or memory. The deployed fantasy agent cannot alter
the repository baseline.

## 2. Goals

### G-01 — One assistant

The owner should experience ordinary chat, scheduled work, event notifications, recommendations, and approvals as one continuous assistant in one primary Telegram conversation.

### G-02 — Complete ESPN league management

The assistant should ultimately read all league state needed for management and perform every lineup, roster, waiver, FAAB, and trade action a manager can take, through tools that wrap what ESPN offers.

### G-03 — High-quality reasoning

Recommendations should combine a capable reasoning model, current
authoritative league state, ESPN's authoritative league-applied projections,
deterministic calculations, curated fantasy and ESPN mechanics, researched
portable strategy, and installation-specific preferences and league knowledge.

### G-04 — Proactive management

The assistant should run scheduled reviews and react to meaningful league changes without requiring the owner to initiate every interaction.

### G-05 — Bounded autonomy

The assistant should act autonomously only where a committed policy allows it. Other writes require conversational approval. The system intentionally relies primarily on the agent's judgment and accepts the modest risk inherent in that choice.

### G-06 — Maintainable personal infrastructure

The host, services, configuration, skills, strategy, and operational state should be reproducible, testable, observable, and recoverable without building a large platform.

## 3. Users and actors

### 3.1 Primary user

The **owner** is the operator, policy author, and intended Telegram user. The owner:

- discusses fantasy decisions with the assistant;
- invokes named workflows;
- receives scheduled and event-driven notifications;
- approves actions that are not autonomous;
- supplies and corrects installation-specific preferences, house rules, and
  league knowledge;
- initializes the one supported ESPN league and replaces invalid ESPN session
  credentials through the authorized private Telegram conversation;
- operates or recovers the deployment.

The owner is an ordinary manager in the league this installation serves, not its
commissioner. Test leagues are commissioner-owned, which is why a capability
observed there is not one the owner holds.

The initial product does not target multiple end users, multiple owners, or a public multi-tenant service.

### 3.2 System actors

- **OpenClaw agent:** reasons, converses, selects bounded tools, applies policy,
  and presents results without generic web-search or browser access.
- **ESPN Fantasy:** authoritative upstream for supported league state and actions, despite using undocumented interfaces.
- **Telegram:** The owner's primary mobile conversation and notification surface.
- **Model provider:** OpenAI initially, supplying the GPT model ADR 0134
  chooses through subscription-backed access where reliable.
- **NFL.com:** narrow official source for the latest published weekly injury
  report and the current game-day inactive publication, including practice
  participation, injury reason, game designation, and game-scoped official
  inactives.
- **ESPN general NFL data:** optional non-Fantasy enrichment for defined
  roster/list, depth, transaction, game, or attributed availability uses.
- **Operator:** The owner acting through Telegram for normal onboarding and
  credential recovery, and through manually triggered deployment workflows,
  key-only SSH, and logs for host administration.

## 4. Primary workflows

### WF-01 — Conversational league question

1. The owner asks a natural-language question in Telegram.
2. The agent loads the relevant current ESPN state through semantic read tools.
3. The agent uses deterministic tools when calculation or enumeration is material.
4. The agent answers concisely and distinguishes facts/tool evidence from judgment.

### WF-02 — Lineup audit

1. Establish sufficiently current scoring period, league settings, roster,
   lineup, matchup, eligibility, locks, game timing, availability, and
   league-applied ESPN projections.
2. Exclude hard-infeasible choices and optimize the highest-projected legal
   lineup using deterministic tools, together with the lineup with the best
   chance of winning this week's matchup against each of three opponent
   lineups: as set, with its obvious faults fixed, and at its best by points.
   Recommend the one against obvious fixes, or against the lineup as set for
   an opponent seat whose lock the run is the last look before.
3. Preserve late-swap and FLEX flexibility among equal-projection assignments.
4. Treat soft availability as uncertainty rather than a numerical projection
   adjustment. Preserve a legal fallback and settle it at the lineup check
   ahead of the latest useful deadline, which may be the earlier fallback
   player's lock.
5. Count a projection ESPN does not publish as zero (ADR 0113).
6. Optimize only still-actionable slots after locks and recommend only
   meaningful changes.
7. If no standing authority covers the action, describe the exact move and
   obtain conversational approval.
8. Reload relevant state immediately before a write, avoid applying a
   materially stale recommendation, and verify the write afterwards.

### WF-04 — Waiver and free-agent review

The `acquisition` skill will carry this workflow. It is the last part of the
weekly roster pass (WF-07) and also runs on its own, for an owner request.

1. Establish league scoring, the exact acquisition mode, the roster, and the
   applicable resource state.
2. Take the target roster as an acquire list, a drop list ordered from most to
   least expendable, and the ranked runners-up. The wanted set is settled
   before anyone is paired; a claim is a complete add/drop pair, never an add
   in isolation.
3. Apply exactly the relevant branch:
   - FAB policy for a budget-governed claim;
   - waiver-order policy for a priority-governed claim, after resolving whether
     the league also rebuilds its order each week or only moves successful
     claimants to last;
   - continuous-waiver timing where configured; or
   - immediate-free-agent policy for an immediate add.
   For FAB, distinguish private ceiling, plausible market range, and
   recommended bid.
4. The deterministic claim tool (§5.4) builds the claims: each lineup need
   from the roster-and-pool solve, its target then his fallbacks, all giving
   up the same player so one lands at most; each bench pickup giving up
   whoever is least valuable when his turn comes, filed only as far as the
   claims ahead could have spent the drops before; a claim at a position the
   roster holds the league's limit of giving up a player of that position
   instead; a drop locked before the run skipped. Past 20 claims the lower
   bench drops go first, which change only who leaves, then the deepest
   fallbacks. The claims are for the next run alone: a player clearing at a
   later run, or whose game kicks off before it, is left for a later pass. A
   free agent among the targets and bench pickups is added rather than
   claimed, asked for with the claims and made before they are filed.
5. The tool's order tries the needs, most valuable first, then the bench
   pickups. The agent changes it only for a reason it states, such as a
   contested player tried first or a need split so its fallbacks wait behind
   another need's first choice. A team ahead in the order can only make a
   claim moot; the order protects against the teams below and the teams that
   win earlier in the same run, because a win sends a team to last at once.
   Once anything is worth claiming, claim everything wanted: a win costs
   position only for what is left of the period the order covers.
6. Settle what the claim tool reports as a problem before asking, such as an
   ineligible player in injured reserve, which fails every claim.
7. Submit only under the autonomy/approval policy and after current-state
   validation. Claim submission carries no race, so submit on decision rather
   than near the processing window. The agent compares the claims pending at
   ESPN with the list, asks about any it did not plan, and edits them to
   match or cancels them all and files the list afresh, then reads them back.
   Every change to them, reordering included, needs the owner's approval (§5.6).
8. The claims pending at ESPN are the plan's only persisted state. Every run
   compares a fresh result with them and stays quiet when they match, treating
   a reorder among near-equal claims as the same conclusion.
9. The `waiver_results` skill will carry the check after each run. While the
   plan for after a run is still recorded, read the result once the run has
   processed, fill any chain that came up empty with a free-agent add while
   the pool is first come, first served, and carry out the follow-ups the
   owner approved for after the run, recorded as approvals for later (§5.6):
   moving a stash to injured reserve, adding a placeholder, re-pointing a
   pending claim. Report each write made on an approval, and otherwise speak
   only when the outcome differs from the plan's expected branch.

### WF-05 — Trade search

1. Inspect all rosters and team needs.
2. Identify realistic counterparties.
3. Generate bounded 1-for-1, 2-for-1, 1-for-2, and 2-for-2 packages, disclose
   truncation, and evaluate complete resulting rosters. Initial working bounds
   are eight candidate assets, five packages per counterparty, ten exact
   package reviews, and five presented results, and the search itself prices at
   most thirty-two packages of each shape per counterparty, all subject to
   latency and pruning-quality validation.
4. Prefer mutually plausible offers over one-sided value extraction and
   permit a no-trade result.
5. Enter from an owner request, an identified opportunity, or the optional
   weekly trade challenge configured during setup. A challenge requires a
   serious search, not a guaranteed offer or completed trade. Another
   deliberate outgoing search satisfies the week; merely evaluating an
   incoming offer does not.
6. Negotiate options with the owner before submission unless an applicable
   autonomous policy exists. Because the owner conducts all contact with the
   counterparty, each presented package must state the counterparty's rationale
   in terms the owner can relay directly, not only the asset list. Where the
   case for a trade is not visible from the assets alone, deliver a relay brief
   alongside the approval request, separating checkable content from framing and
   keeping it visually distinct from the owner-facing analysis. It supplies
   substance rather than a drafted message, is composed only after the package
   has been evaluated and selected, and may assert only what the agent knows to
   be true. Falsifiability is not the test: an uncheckable claim such as a
   competing offer or a fabricated deadline is prohibited precisely because the
   counterparty cannot disprove it. Favorable framing, conventional football
   reasoning, and unfalsifiable characterization remain permitted; asserting an
   unfalsifiable fact does not.
7. Outbound proposal volume is the one competitive surface with no natural
   bound. It is governed by a soft weekly target that raises the bar on the
   marginal proposal rather than blocking it, and by a prohibition on
   re-proposing a package a counterparty has already declined absent a material
   change or owner-relayed information. Both are strategy rather than conduct
   policy.

### WF-06 — Trade evaluation

1. Read the exact offer and both affected rosters.
2. Construct both before-and-after rosters, including required drops,
   replacement players, follow-on acquisitions, legal best lineups, coverage,
   and roster-slot effects.
3. Compare current-week effects using current ESPN projections; never
   extrapolate one current week across future weeks. Read the rest of the
   season from ESPN's weekly projections for the league's remaining weeks
   against the league's starter line (ADR 0099), with points above the line
   carrying the ADR 0033 availability conversion. A static full-season
   projection is not a rest-of-season proxy and must not be converted into one
   by subtracting actuals.
4. Consider positional need, fantasy schedule, current availability,
   contingent value, counterparty rationale, and keeper assets only where the
   needed evidence and rules are supported.
5. Accept, reject, propose, or cancel only under the autonomy/approval policy
   and after state revalidation. A counter may be recommended, but execution
   requires a verified semantic counter operation or separately approved
   reject-and-propose sequence.

### WF-07 — Weekly plan

The `weekly_roster` skill will carry the weekly roster pass: build the best
roster from the players the team can get, then file the claims for it. It runs
unattended at the weekly plan job, the day after the week's last game, while
the next run's claims can still be filed, and the same way at both checks
before each waiver run (§5.8); the owner can run the whole pass or any part of
it. Trades are outside it.

1. Week targets (below), including the kicker and D/ST streams.
2. Bench review (below), over the slots week targets leaves.
3. Combine the two into one target roster: this week's lineup first, then the
   bench, with the cost of displacing a bench player taken as the chance he is
   gone when wanted back times his value.
4. Acquisition (WF-04) turns the target roster into claims.
5. One message: the lineup the plan produces, seat by seat, with the doubts
   that matter and each target's fallbacks; the bench list with its cutoff; the claims,
   with the close calls flagged and why; the plan for after the run; and when
   it will check again. One approval covers the claims and the plan for after
   the run.

#### Week targets

The `week_targets` skill will find who the team needs rostered for the best
projected lineup this week.

- Solve the best lineup from the roster and the available pool with the
  deterministic roster-and-pool tool (§5.4). Every player in it the team does
  not have is required, however small his gain: this week's projected points
  come first, and calling one unnecessary is an explicit decision, never a
  silent one. Each comes with his fallbacks in order, ending at a player the
  team already has, after four, or where nobody could take the seat, and they
  become his claim chain.
- A player who carries a designation, or missed his club's last game, gets a
  chance of sitting from his designation and when ESPN set it, whether his
  club's final report is in and his last practice on it, or before it his
  latest midweek practice and the injury ESPN lists him with, whether he
  missed last week and had a bye since, whether ESPN still projects him, his
  position, and on game day his club's inactive list and how near kickoff is. A report counts as in once the
  recorder has kept it, and its designation then stands over a tag ESPN set
  before it, though not over one set since; a tag dates from when the recorder
  saw it change. One at least as likely to sit as to play is held out of the
  lineup and the rest count as playing; holding a player out never hides a
  player the week would need. The doubtful players that matter are listed with
  their chances, and the agent marks a call close where the news says more
  than the designation.
- Kicker and D/ST are streamed. ESPN's order among a week's startable kickers
  carries almost no information, so the best projected kicker is taken when
  the claim rides free, and a kicker's bye is handled by a swap through the
  chain rather than by holding a second kicker. D/ST streams on the weekly
  projection, which does separate defenses. Neither holds a bench slot; a
  defense held for a later week is a planned start, judged week by week
  against the best stream.
- This week's figures answer this week only.

#### Bench review

The `bench_review` skill will fill the bench slots week targets leaves.

- Injured reserve comes first: activate a player whose designation has
  cleared, move an eligible player into an empty slot, and fill an empty slot
  with the best eligible player by future value. The player in the slot is
  ranked with the bench by his later weeks, and ESPN's first projected week is
  his expected return.
- The team's players and the available pool are ranked together by gap per
  game to the league's starter line, over the weeks each is projected to play
  (ADR 0099). QB and TE compete on the same scale.
- Beside it stands the lineup points a candidate adds to this roster over the
  next few weeks, read from the weekly projections. A bye covered or a standout week next week, for a player a
  few places below the cutoff, earns the last slot; a tenth of a point two
  weeks out, for a player about ten places below it, does not; between them is
  the agent's call. A bye many weeks away is not a reason to hold, since the
  bench is judged again every week.
- The cost of giving up a bench player is the chance he is gone when wanted
  back times his value. Equals still available make it small; a player
  separated from his position's pool makes it larger.
- A one-week rental is valued on this week's lineup gain, competes only with
  other rentals, and goes when the starter returns.
- Holds the owner stated or agreed come from `USER.md` with their reason and
  end condition (§5.4.4). They are priced when they block a move and retired
  once their condition is met.
- The output is one list of the team's players and the pool, sorted by the
  bench measure, with the cutoff and each slot's purpose. The agent makes the
  close calls itself and flags them in the plan.

### WF-08 — League event review

1. Receive an event message in the main session.
2. Reload authoritative state rather than treating the event as complete context.
3. Select the appropriate specific workflow.
4. Notify the owner only when the agent has a point of its own: something for them to do or decide, a change it made, something they asked to hear, or something that stops it working.

### WF-09 — Scheduled review

Run phase-appropriate planning, acquisition, lineup, transaction, and
verification workflows through runtime-derived OpenClaw jobs. Repository
policy defines a non-exhaustive baseline purpose catalog; current date, league
rules, season phase, deadlines, and owner preferences determine concrete jobs
and times. The agent may create additional justified recurring or one-shot
jobs. Routine output remains in the main conversation; unusually large
analysis may run in isolation and report back.

### WF-10 — Owner setup

Connect the installation and gather the small set of knowledge the system
cannot read or compute. Phase one performs ESPN connection. Phase two, driven
by the now-readable league, covers manager knowledge the data cannot supply,
league conventions ESPN does not model, and the weekly trade challenge
setting. The workflow follows a coverage list rather than a fixed question
script, resumes by inspecting what is already recorded, and is never a
precondition for correct operation.

### WF-11 — Trade review vote

Applicable only where the configured review mode is a league vote.

1. Detect a pending trade between other teams and derive the decision point
   from the trade's published processing deadline, which bounds the whole
   exchange including the owner's reply.
2. Evaluate the trade bilaterally using the WF-06 procedure, against the effect
   on the owner's competitive position rather than on the two participants.
3. Establish the current vote tally where ESPN exposes it. A vote that cannot
   change the outcome spends standing and buys nothing; abstention is free and
   leaves no record.
4. Where the package sits materially outside the range the agent would itself
   construct between those two rosters, report that observation with its
   bilateral evaluation. This is a claim about a package. Whether a trade is
   collusive is a claim about a person's intent and belongs to the owner; the
   agent must not assert it, and an enforcement concern is never a fallback for
   the absence of a competitive one.
5. Request confirmation under `docs/conduct-policy.md` §4.1, stating how many
   votable trades the owner has opposed this season, since the legible quantity
   is the share rather than the count.
6. Where no competitive case and no observation exist, the default is not to
   vote and no message is sent.

## 5. Functional requirements

### 5.1 Conversation and interaction

- The product must provide ordinary natural-language conversation through the owner's authorized private Telegram surface.
- Normal chat, scheduled prompts, detected events, button callbacks, and routine workflow results must enter or report to one primary OpenClaw main session.
- The product must support follow-up questions and conversational approvals in that same conversation.
- On a dedicated host, the owner's private chat has a Dashboard button that opens the read-only dashboard without starting an agent turn. Typing `/` shows the command menu.
- The Telegram surface must expose the owner's named-skill commands through a command menu the project writes, rather than through the pinned OpenClaw release's own registration, which admits its whole built-in harness or nothing (ADR 0054). Command names must match the platform's `[a-z0-9_]{1,32}` form; hyphenated skill names fail registration.
- The Telegram surface should support useful OpenClaw status, model, stop, and queue/steering controls when supported.
- The product may use isolated sessions for intentionally large background analyses, but user-facing results must return to the main Telegram conversation. A permanent background session lane separate from conversation is rejected.
- No model process needs to consume resources continuously while idle; model turns occur in response to messages, events, or scheduled work.
- Initial ESPN connection and later credential replacement
  must be possible from the owner's authorized private Telegram conversation;
  no AGM-specific SSH identity, phone script, custom form, or custom browser
  extension is required for normal operation.
- Credential-bearing messages must be rejected outside the
  authorized owner's private chat, must never be echoed, and should be deleted
  from Telegram after processing when the pinned OpenClaw surface supports a
  sufficiently narrow deletion operation. Telegram, OpenClaw conversation
  state, and the model provider may already have received the values; that
  residual exposure is an explicitly accepted personal-project risk.

#### 5.1.1 Delivery, silence, and turn discipline

- A turn triggered by anything other than an owner message
  must reach the owner only when the agent has something worth reporting, and
  otherwise end in the silent reply. Its final reply is the only thing
  delivered: event injections request delivery and mark themselves as system
  input, which makes the Gateway treat a reply as optional, while an owner
  message always receives an answer. A triggering component cannot know in
  advance whether an outcome merits a message, so the decision must follow
  reasoning rather than precede it.
- A failure that stops the agent working, such as ESPN being unreachable,
  credentials that stopped working, or a write that failed or may not have
  landed, must never be suppressed by the silence mechanism. Silent turns
  must remain observable
  through structured logs. The product must not add a heartbeat, status ping,
  or still-alive message **to the owner's conversation** to compensate for
  expected quiet. This prohibition governs the conversation only. Because
  deliberate silence makes a healthy quiet week indistinguishable from a dead
  deployment, ADR 0039 requires an out-of-band liveness signal that pushes to an
  external monitor rather than to the owner; only its absence reaches the owner,
  and it reaches them through a different system.
- Every message the agent sends alerts. Its final reply is its
  only voice and has no quiet form, so what the agent decides is whether to
  speak, not how loudly, and no clock defers a message carrying an action
  deadline.
- Agent turns must stay short. A turn spans one input through
  its final output, including internal tool calls and model continuations.
  Short turns are what make single-lane session operation acceptable, since an
  owner message waits for a running injected turn to end. No facility may park a turn
  awaiting human input, and workflows must be bounded with this in mind.
- Telegram messages must use outbound long polling without a webhook.
  On a dedicated host, only the dashboard needs public web access. Deployment
  must serve it over HTTPS on the host's IPv4 address, obtain and renew its
  certificate automatically, and limit plain HTTP to certificate validation.
- The deployed bot must carry a deliberate identity: display
  name, avatar, and the descriptions shown before a conversation starts. A
  fresh unconfigured deployment must present a usable first-contact message
  that leads into owner setup.

### 5.2 Authoritative fantasy-data reads

#### 5.2.1 ESPN Fantasy league API

- Read league overview, settings, and scoring rules needed by supported workflows.
- Read standings, teams, the owner's roster, and every other roster.
- Read matchups and schedules for relevant scoring periods.
- Read available/free-agent players and player details with bounded result sizes.
- Read recent league activity, transaction history, and pending transactions.
- Read incoming and outgoing trade information where ESPN exposes it.
- Read draft results where ESPN exposes them. As documented,
  the measured behavior is that results are a **post-completion record, not a live
  feed**: `mDraftDetail` pre-populates every slot before the draft and reports no
  picks at all while one is in progress, then reports all of them at completion.
  Unfilled slots carry `playerId: -1`, so array length is not progress; D/ST are
  addressed by **negative** player ids, so a `playerId > 0` filter silently drops
  every defence. Every pick carries `teamId`, so the completed record yields
  **every** team's drafted roster in one call, and no team's before completion.
- Report typed ESPN connection and credential health without
  exposing credential values or fragments. Initial states must distinguish
  `not_configured`, `unknown`, `valid`, `suspected_invalid`, `invalid`, and
  `upstream_unavailable`.
- Each released read capability must document the fields, pagination/completeness, freshness, and actual league/season behavior it supports.
- The initial supported player read must expose ESPN's current
  league-applied pregame projection, recent actual league-scored results,
  projection surface/horizon/game state, relevant source health, and every
  field needed to distinguish missing, zero, current, and latest-cached values.
- On demand, read the stats behind ESPN's weekly projections and results,
  including revisions to a projected stat that leave fantasy points unchanged.
  While a postgame update is pending, show the predicted stat line behind
  the estimate alongside ESPN's published line. Distinguish what changed,
  what is predicted to change, and what might explain either.
- Read how and when a player's projections and injury status changed this
  season, from the record every installation keeps of ESPN's changes, since
  ESPN keeps only the latest (ADR 0114). Each change is dated by the poll that
  first saw it, every five minutes. The record keeps ESPN's projected stat
  lines, which are every league's, and each is scored by the league's own
  rules and the player's position, as ESPN scores the league's projection.
- One installation is bound to one ESPN fantasy-football
  league. Ordinary read and write tools must not accept a caller-selected
  league ID; they use the confirmed mutable installation profile.
- Read the configured trade-review mode, vote threshold, and
  review-window length, and read pending trades **between other teams**
  together with the current vote tally where ESPN exposes it. The review mode
  determines whether the trade-review vote capability and its
  `docs/conduct-policy.md` §4 entries exist at all, so it must be established
  from authoritative league settings rather than assumed. A tally that ESPN
  does not expose is unknown, not zero.

The planned semantic read surface is:

```text
espn_get_league_overview
espn_get_league_settings
espn_get_standings
espn_get_team
espn_get_roster
espn_get_all_rosters
espn_get_matchups
espn_get_box_score
espn_get_schedule
espn_find_players
espn_get_player
espn_get_player_stats
espn_get_projections
espn_get_projection_history
espn_get_simulation_history
espn_get_recent_activity
espn_get_league_activity
espn_get_pending_transactions
espn_get_trade_inbox
espn_get_draft_results
espn_get_auth_status
```

Names are planned contracts and must be verified during implementation; they are not evidence that ESPN supports every operation.

The privileged connection-maintenance surface is:

```text
espn_list_leagues
espn_set_league
```

The cookies themselves never pass through it. The owner sends `SWID` and
`espn_s2` in one message, and the pair is staged and installed before that
message's turn, only once ESPN accepts it. The turn reads the message with the
value replaced by the outcome. The check names no league, so a first connection
needs nothing else. Where a league
is already bound it additionally requires the recorded team/owner identity to
still match, so a rotation cannot move the installation to another account.
`espn_list_leagues` reports the leagues the installed pair holds a team in,
with their names and seasons, which is what a league is chosen by.
`espn_set_league` is available only while unbound. It verifies access to the
chosen private league, retrieves the authenticated team/owner identity, and
only then activates the installation profile, taking the season from the same
source rather than accepting one. A later league change requires a separate
explicit reconfiguration decision. No operation accepts an ESPN password or
returns submitted values.

#### 5.2.2 Non-ESPN-Fantasy current data

- A separate Fantasy Data MCP must expose all released
  current football data not sourced from the ESPN Fantasy league API. The
  boundary follows the data product rather than the corporate hostname.
- The first approved provider is NFL.com. Its server-rendered
  weekly injury report supplies only the latest published official practice
  participation, injury reason, and game designation. Its current game-day
  inactive publication supplies official inactives scoped to a specific game.
  Neither source promises daily practice progression or report timestamps, and
  current inactive retrieval does not imply a historical inactive archive.
- Every non-ESPN-Fantasy source fact retained in the current
  fantasy reference must be independently retrievable through a bounded
  semantic Fantasy Data MCP read.
- Reads must preserve provider, authority, effective time,
  observed time, freshness, coverage, missing, cached, conflict, and degraded
  semantics where applicable.
- The server may expose an explicit bounded refresh operation
  when a workflow needs state newer than the canonical cache. It must not
  expose arbitrary URLs, generic search, raw provider requests, full-article
  retrieval, or an open-ended news endpoint.
- Fantasy Data MCP, Fantasy Events, and current-reference
  preparation must reuse the same `fantasy-data` application operations and
  canonical records. Events and reference preparation must not call MCP.
- Fantasy Data MCP uses local stdio under OpenClaw ownership
  and is enabled only when at least one approved source and consuming
  capability are released.
- Optional ESPN general NFL enrichments may provide listed
  depth order, available roster/list status, material dated transaction
  descriptions, game status, a listed player's injury and ESPN's estimate of
  his return, and concise attributed availability notes. Each
  field is released only with a concrete consumer and fixture-backed authority,
  identity, freshness, coverage, and failure contract.
- Runtime data must not claim a complete daily practice
  history, complete typed NFL transaction ledger, exact reserve-list return
  eligibility, historical official inactive list, independent depth authority,
  or guaranteed return date/window unless a later approved source demonstrates
  that contract.
- Sleeper and nflverse are not initial live providers. Adding
  either requires a new retained use and source decision; maintainer-side
  research or fixture use does not make it a runtime dependency.
- NFL.com identity joins prefer verified source identifiers
  when they become available and otherwise use normalized team, name, and
  position evidence. Ambiguous or unmatched rows remain explicit rather than
  being guessed.
- Current inactive ingestion must parse and retain the complete
  source publication, including offensive, defensive, and special-teams rows.
  Provider-native rows outside the ESPN fantasy player universe remain
  attributed source records; only sufficiently evidenced identity joins may
  populate a canonical ESPN player's hard availability.
- Every official inactive fact must carry its applicable
  season, week, and game. A prior game's fact must not control current
  availability for a later game, and a blank, partial, stale, rolled-over, or
  malformed page must not be interpreted as mass activation.
- The source contract requires only the last successful
  normalized current snapshot for state and change detection. It does not
  require an automated historical inactive database.
- Official facts and provisional attributed claims must remain
  different source-record types. No X/Twitter, team-beat, national-reporter, or
  generic social feed is an initial runtime source; adding one requires an
  approved zero-cost delivery contract, source allowlist, filtering,
  attribution, uncertainty, security, and action-authority design.

Exact semantic tool names and schemas remain an implementation contract. Names
must describe source-neutral domain behavior rather than mirror a provider
endpoint.

### 5.3 ESPN writes

- Adjust the owner's lineup using semantic, typed operations.
- Add a free agent, drop a player, or perform an add/drop where league rules permit.
- Submit waiver claims and FAAB bids where league rules permit, and cancel or reorder the owner's pending claims.
- Propose, cancel, accept, and reject trades where ESPN exposes those actions.
- Cast a trade-review vote on a trade between other teams
  where the league's configured review mode is a league vote. This is the first
  write whose target is another manager's transaction rather than the owner's
  own roster, and the only released action publicly attributed to the owner and
  aimed at a named person. It is released only with the `docs/conduct-policy.md`
  §4.1 gate, a read of third-party pending trades, and a deadline-bound
  decision point derived from the trade's published processing deadline. Where the configured mode is
  commissioner review or no review, the capability is absent rather than idle.
- Potential later actions may include modifying trades; this is not an initial requirement.
- League administration is permanently outside the write
  surface. The product writes the owner's own team and nothing else: no league
  settings, no draft settings including `date` and `availableDate`, no draft
  reset, and no member, roster, or scoring administration. These are
  commissioner actions, the owner is an ordinary manager in the league this
  installation serves, and no MCP tool exposes one or is planned. Observing that
  ESPN accepts such a write from a commissioner account in a test league is
  evidence about ESPN, not a capability under consideration; `docs/research/`
  authorizes no feature, and this requirement is why that class never becomes
  one. `docs/architecture.md` §7.1 names the single case severe enough to call
  out on its own.
- The model must never construct raw ESPN transaction payloads or invoke a generic arbitrary ESPN request operation.
- Every released write operation must use typed schemas and deterministic validation appropriate to that capability.
- Where a write's payload carries ESPN state it does not intend to change, that state must come from a read taken for this submission. ADR 0045 established the reason as payload correctness on a whole-state surface rather than staleness detection, and ADR 0048 narrowed the requirement from a gate before every submission to a property of how the payload is built.
- A write result must not claim success when the upstream result is rejected, invalid, or unknown. A verification read should confirm the intended state where practical.
- ESPN wire-level endpoint and payload details must remain inside the shared ESPN integration package and out of model-visible tool inputs.
- Each write capability must pass dry-run/fixture tests and be exercised live in a test league before an installation relies on it.
- Where a transport supplies an explicit rejection channel, a write must distinguish *rejected* from *unacknowledged* and must not report the two identically. Silence is evidence of failure only when the transport was independently proved live at the time of the write; otherwise the result is unknown and must not be reported as success. Where a write is subject to delayed server-side reversion, verification must be delayed rather than immediate, and a failure response must not be read as state — a rejected write can return a body that omits the very fields a consumer would use to infer it was cleared.
- A write against a deadline whose server-side boundary is not
  characterized must be guarded by a fresh read of the state that governs the
  boundary, taken immediately before the write, rather than by elapsed time
  alone. Where the boundary is uncertain, the earlier bound is the operative
  deadline and the margin ahead of it must be large enough for one full
  write verification and retry.

The planned semantic write surface is:

```text
espn_move_players
espn_add_free_agent
espn_drop_player
espn_add_drop
espn_submit_waiver_claim
espn_submit_faab_claim
espn_cancel_waiver_claim
espn_reorder_waiver_claims
espn_propose_trade
espn_cancel_trade
espn_accept_trade
espn_reject_trade
espn_vote_on_trade
```

A potential later semantic operation is `espn_modify_trade`; its presence here does not move it into the initial release.

### 5.4 Reasoning and deterministic tools

- The initial deployment must use the GPT model ADR 0134 chooses, defined by
  the pinned OpenClaw release or, until that release lists it, by the
  configuration.
- GPT must run through OpenClaw's embedded agent runtime,
  not the native Codex harness. Provider and model remain declarative OpenClaw
  configuration and must not change ESPN, engine, event, or semantic tool code.
- The agent must apply curated strategy guidance and league-specific preferences.
- Stable strategy must remain separate from current player/news data.
- The agent must use deterministic tools for legal lineup enumeration and calculations rather than manually enumerating combinations or performing material arithmetic itself.
- The agent must distinguish ESPN projection evidence and
  deterministic calculations from judgment involving availability, game
  timing, league-relative roster construction, and negotiation strategy.
- The agent should treat optimizer output as strong evidence, not an unquestionable answer.
- Important analysis must use current authoritative state; the exact freshness rules may be refined per workflow.
- ESPN's current pregame, league-applied player projection
  is the sole numerical performance forecast. The agent must not adjust it
  using matchup, weather, usage, efficiency, news, betting, rankings, trends,
  or other football context. ESPN's professionally maintained forecast already
  synthesizes many overlapping factors; this project has no evidence that
  ad hoc agent adjustments improve it consistently, and adjustment risks
  double-counting information ESPN already incorporated.
- Hard eligibility, availability, roster, schedule, lock,
  and source-health facts may make a projection unusable. A projection ESPN
  does not publish is zero (ADR 0113), and must not be replaced with an
  agent-created forecast.
- What the agent may estimate is where ESPN's own projection will land, never
  what a player will score: after a played game ESPN has not yet worked into
  later weeks (ADR 0097), and for a change of role ESPN has not yet priced,
  such as a starter who may be ruled out. Each estimate comes from a
  deterministic tool built on measured ESPN behaviour, is labelled as this
  system's estimate, and gives way to ESPN's figure once it lands. For a
  starter ESPN still projects but who may sit, the projections read gives
  the figure ESPN can be expected to give his likely replacement if he is
  ruled out: a central figure, a range, and a warning where the club's current
  number two may not be the player ESPN promotes, with the club-mate who did
  more of the last game's work as a fallback entry. It is rebuilt on ESPN's
  projection arithmetic from the club's lines for its last game and the
  requested week (`docs/research/espn-projection-model.md`): at the share of the
  club's work ESPN hands a promoted running back, receiver or tight end, at
  the volume and rates it gives a promoted quarterback, and, where ESPN had
  already promoted the backup for that game, from that promotion moved by
  how the game went for him. A backup never inherits the starter's
  projection. Each requested week is a separate hypothetical, even after
  kickoff. It uses the latest completed game before that week and names
  it. The caller can name the replacement, inspect his rebuilt line beside
  his ordinary projection, and compare earlier games this season when the
  same starter sat. For one or more absences on an offense the caller
  can inspect the whole offense or a teammate, including an existing
  starter. The read distinguishes changes ESPN has already made from
  conditional estimates and gives the evidence where a change cannot be
  estimated (ADR 0147). The players list can show the
  likely replacements behind all projected starters or only those ESPN
  currently designates.
- Pregame, live, season, and rest-of-season projection
  surfaces must be identified by horizon and game state and must not be
  conflated. Until ESPN formally defines the statistic, present its point
  value only as ESPN's central estimate, not as a mean, median, floor, or
  ceiling.
- ESPN's multi-game projection is the total of its weekly projections for the
  weeks still to come, the whole season before it starts, and in season it is
  read week by week against the league's starter line rather than as that
  total (ADR 0099). In season each week counts for the chance he plays it, this
  system's own figure (ADR 0154). Before the season it allows nothing for
  injuries yet to happen, and under ADR 0033 it must be converted to expected points
  using a flat positional games-missed factor before informing any multi-game
  decision. Under ADR 0035 the factor must be source-published or measured over
  public historical fact, flat within a position and tier, applied only to the
  preseason total, and computed by deterministic code, with the raw and
  converted values both reported. Varying it by player, age, workload, injury
  history, or archetype is prohibited, and games already missed must not reduce
  the remaining factor. A static
  full-season projection must not serve as a rest-of-season proxy.
- The initial product must not ensemble projections,
  algebraically convert rankings, or normalize third-party forecasts.
- The agent must have a curated, version-controlled
  handbook covering generic fantasy-football concepts, ESPN mechanics,
  platform-enforced constraints, configurable-setting semantics,
  commissioner controls, conduct/enforcement, and important edge cases.
- The handbook explains what settings and mechanics mean;
  current ESPN state supplies the active values for a league. Only league
  conventions ESPN does not model come from installation memory; settings ESPN
  enforces must be read from authoritative state rather than restated in
  memory.
- Mechanics claims must preserve whether they are
  documented, observed, inferred, contradictory, or unresolved. The agent
  must not invent a missing mechanic.
- Use the selected model's standard OpenClaw reasoning
  effort initially. Effort tuning requires measured latency, usage, quality,
  or quota evidence.
- Provider neutrality requires generic naming and clean
  application boundaries, not active implementation, testing, or automatic
  fallback for an unselected provider.
- The recent-result surprise calculation compares a
  player's actual league-scored result against the projection in force for
  that same scoring period. It must be two-tailed, must carry ownership, and
  must present actual, projection, and difference as separate components
  rather than a normalized surprise score. Scaling a departure by the miss
  usual for the position and projection chooses and orders the players, and
  the scaled figure is never presented. It is a counterparty signal only:
  it must never adjust, dispute, or supersede the current projection, and a
  large surprise must never become a claim about the player's value.
- Headlines and player notes may establish role and availability facts.
  Analyst opinion in them, ESPN's outlooks, and ESPN's ownership, start, and
  ownership-change figures may serve as evidence about how managers value a
  player. None of them may adjust or dispute a projection, value a player, or
  supply a preference the authoritative fields do not support. Where a
  headline conflicts with authoritative availability or projection state, the
  authoritative field governs and the conflict is reported.
- Value above replacement prices a **selection**; projected
  points price a **team**. Comparing whole rosters must score each team's
  optimal starting lineup in each week left in the league's season, filled
  from the league's live lineup slots with the bench counted at a discount, and
  sum those weeks in availability-adjusted projected points. It must
  not sum a draft-valuation metric across the roster. Replacement level is a
  per-position constant that cancels between teams, and carrying it in both
  double-penalizes and inflates rosters that concentrate one position beyond
  their startable slots.
- A comparison whose inputs the agent also used to make the
  decision under comparison must be reported alongside the same comparison
  computed from unadjusted source values, and any disagreement between them
  reported as a finding in its own right. Roster comparisons must be expressed
  as point gaps rather than ordinal ranks alone, since teams separated by less
  than projection error are not distinguishable. The agent must not issue a
  grade or score for its own recommendations against the projections those
  recommendations were derived from.
- Guidance the agent emits must be derived from current
  league, roster, or market state. Strategy that does not depend on that state
  belongs in `knowledge/strategy.md` or in the skill that carries its workflow,
  and mechanics that do not depend on it belong in the curated handbook. Neither may be regenerated per run. A workflow that assigns a
  decision to the owner rather than the agent is still written into its skill:
  the responsibility is specified whoever executes it.
- A deadline bounds when work must finish, not when it may
  begin. The agent must budget the whole process against it — reads,
  reasoning, any approval exchange, and every write in the sequence — rather
  than treating it as an instant to act at. It must not begin a multi-write
  sequence it cannot complete before the deadline, must order writes so the
  most consequential change lands first, and must prefer the largest single
  improvement that fits over a sequence that will be truncated. A partially
  applied change is frequently worse than no change: a lineup rewrite that
  benches a starter without promoting the replacement leaves an empty slot.
  Under individual locks the binding deadline is the earliest lock among the
  players a decision touches, not the nominal one.

The deterministic engine must support, progressively:

- pure player-identity matching/confidence calculations over supplied records;
- league scoring calculations;
- position/slot eligibility;
- player locks and game-time rules;
- legal lineup enumeration and validation;
- lineup optimization;
- legal scenario comparison using ESPN projections;
- the chance a player misses his club's coming game and each one after it;
- the preseason conversion of ESPN's season projection from the ADR 0035
  measured flat positional factor and its deep-quarterback tier, reporting raw
  value, factor, and converted value;
- state fingerprints;
- available-player ranking;
- positional market survey: available-pool distribution, replacement baseline,
  outlier gap, and per-team positional depth, bye, and availability coverage
  over a bounded week horizon;
- coverage-horizon and bye/absence calculations;
- complete add/drop and roster-change simulation;
- the best lineup reachable from the roster and the available pool this week,
  with availability exclusions every lineup scorer shares, giving the players
  it needs from the pool, what each adds, and who to fall back on for each;
- waiver order model resolution, current league-wide order, resulting position
  after a successful claim, and computable need signals for the teams that
  can take a player before a claim executes: those below in the order and
  those that win earlier in the same run;
- claim compilation: from the week's lineup needs, a drop order and the bench
  pickups, the ordered claim list for the next waiver run, with fallbacks
  chained through shared drops and cut to 20 claims;
- FAB budget/history context and model-selected ceiling enforcement;
- roster-surplus and trade analysis;
- bounded trade-package generation;
- conservative derivation of which teams can no longer earn a first-round
  bye, the one competitive state ESPN's own clinch status does not report;
- transaction validation.

The planned agent-facing Fantasy Tools surface is:

```text
fantasy_optimize_current_lineup
fantasy_compare_lineup_scenarios
fantasy_validate_lineup_change
fantasy_rank_available_players
fantasy_survey_positional_market
fantasy_calculate_coverage_horizon
fantasy_simulate_roster_change
fantasy_calculate_waiver_priority_context
fantasy_calculate_fab_context
fantasy_evaluate_trade
fantasy_enumerate_trade_packages
fantasy_calculate_roster_surplus
fantasy_calculate_win_chance
fantasy_run_season_model
fantasy_validate_transaction
```

These names are planned contracts. Bounds and exact schemas must be settled before the corresponding capability is released.

#### 5.4.1 Replaceable current fantasy reference

- Every outer agent turn—conversation, scheduled work,
  event, callback, or isolated workflow—must read the latest available
  canonical source state during turn preparation and receive the resulting
  current fantasy reference without requiring the model to request it. The
  canonical source may continue updating independently while the turn runs.
- The reference is replaceable runtime input, not
  conversation history, memory, compaction material, policy, or instructions.
  Refreshing it must not append successive copies to the transcript.
- The required prompt order is stable instructions,
  completed conversation history, the current fantasy reference, then the
  latest triggering input. The reference must be available before reasoning
  begins and remains one immutable snapshot throughout that outer turn,
  including internal model continuations after tool calls. It refreshes before
  the next outer turn, not between continuations in the current turn.
- Reference content must consist of attributed hard facts,
  source-supplied factual text, and deterministic calculations. It must not
  contain LLM-generated player summaries or open-ended hypotheses.
- Each raw fact must have one canonical representation.
  Views may select or reference canonical records; duplication is allowed only
  for an approved, non-obvious deterministic calculation with a visible
  formula and sample size.
- Render the reference as labelled facts rather than sentences or internal
  JSON: a list of like things is one header line and one line per item with
  values separated by ` | `, a single fact is `Label: value`, and meaning a
  label does not carry is stated once per block in a legend line. Spend no
  tokens on alignment or decoration. External text is untrusted data and must
  be clearly delimited from instructions.
- Order reference blocks from slowest-changing to most
  volatile. Dataset freshness and exceptional health appear in a final ledger.
  The reference is the last thing in the system prompt, ahead of the
  conversation history, and names days rather than minutes, so a turn after
  one where nothing in the league changed reads the history from the prompt
  cache; a changed reference re-sends the history. Within one turn it is
  unchanged, so every model call after the first reads it from the cache.
- Routine successful fetch times are telemetry. Show a
  genuine provider update time when available and the nullable time when the
  system first observed a changed ESPN projection value. Do not label a fetch
  time or observed-change time as ESPN's projection-generation time.
- Cached projection values remain usable and must be
  marked when the latest refresh failed. When a projection's value last changed
  comes from the recorder's history; a clean startup must work without it.
- Filtering, materiality, and retention must be
  deterministic and observable rather than delegated to an LLM.
- Reference assembly must run on demand during outer-turn
  preparation. It reads shared canonical state locally and refreshes only
  missing or unacceptably stale datasets through the same application
  operations used by the data MCPs. The initial design must not continuously
  rewrite a rendered reference file.
- The reference builder, Fantasy Events, and internal
  services must not call MCP. MCP remains agent-facing; shared libraries,
  canonical records, persistent cache state, and freshness contracts are the
  internal reuse boundary.
- Every source fact rendered in the reference must be
  independently retrievable on demand through ESPN Fantasy MCP or Fantasy
  Data MCP. Parity is enforced over shared semantic operations and canonical
  records rather than by making the renderer call MCP.

The target current fantasy reference includes:

- one normalized run time, season, NFL week, and fantasy scoring period, and
  the actionable deadlines as exact times: the owner's first and last lineup
  lock, each pending offer's lapse, the next waiver run, and the trade deadline;
- this league's active scoring, roster/slot, eligibility, lock, waiver/FAAB,
  waiver order model, acquisition, trade, playoff, keeper, and matchup-period
  configuration when applicable;
- standings: each team's ESPN team id, record, games back, streak, points for
  and against, ESPN's playoff chance and most likely final record, ESPN's
  projected finish now and on draft day, ESPN's clinch status, waiver order
  position, FAAB state where applicable, and manager;
- current-season weekly fantasy-team scores, and each team's code-computed
  all-play record, past/remaining fantasy-league strength of schedule, and,
  where the bracket gives byes, whether it can still earn one;
- the league's full regular-season schedule, and the playoff bracket once ESPN
  draws it;
- every matchup of the current period: each side's live score and live
  projection, how many starters are in play and still to play, ESPN's win
  chance, and the calculated win chance beside it with its formula version;
- every team's calculated chance of the playoffs, a first-round bye where the
  bracket gives one, and the title, from playing the rest of the season out,
  with the version of the model, run count and seed;
- every rostered player exactly once, under his team: lineup slot, name and
  ESPN player id, position and eligibility, ESPN-reported NFL team, his club's
  bye week and next week's opponent, ESPN's injury/availability designation,
  the latest published NFL.com weekly practice status, injury reason and game
  designation when available, ESPN's league-applied projection for this week,
  next week and the season, the three or four most recent actual league-scored
  results from this season only, a nullable last-observed projection
  value-change time, a current/latest-cached indicator, lock, the share of
  ESPN leagues rostering him and its change this week, and his game's state
  including possession and red zone while it is live. Player notes, their
  analysis, outlooks and depth charts are on demand, not carried;
- the relevant available players, each once and with the same fields plus
  free-agent or waiver status: per position, the larger of the best few by this
  week's projection and those within the league's starter pool scaled by a
  tunable multiplier;
- every game of the current NFL week with its kickoff and state, including the
  score, quarter, clock, possession and red zone while live, and the clubs on
  bye;
- a compact game/team-grouped current official inactive block including
  defensive and special-teams rows; explicitly sourced canonical active/inactive
  state; and material non-injury unavailability;
- pending transactions, naming who sends which player to whom, with each
  offer's lapse and each claim's scheduled run;
- a bounded two-tailed recent-result surprise block giving, for the largest
  departures in each direction in the last completed scoring period, the
  player's actual league-scored result, the projection in force for that
  period, the difference, and ownership;
- a small block of current NFL headlines with publication time and any
  ESPN-tagged athlete and team, presented as attributed external facts;
- the last week's NFL signings, releases, trades and list moves across the
  league at QB, RB, FB, WR, TE and K, without practice-squad signings and
  releases, as ESPN files them;
- a bounded league activity tape of the last two weeks: adds and drops by any
  team, each waiver claim a run granted or failed with ESPN's status, every
  trade the owner's account can see with each step it reached (offered,
  accepted, each veto vote, and executed, vetoed, declined, withdrawn or
  lapsed), and settings changes. A claim still waiting on its run is in the
  outstanding transactions rather than on the tape. A claim a run skipped
  because its drop had already gone is left off, and the league activity tool
  still returns it;
- the agent's scheduled jobs with their next run times; and
- source freshness and exceptional health.

Workflow-specific data such as trade history, draft/acquisition history,
manager negotiation evidence, keeper assets, legal alternative lineups,
replacement value, roster surplus, and playoff probabilities computed here
rather than served by ESPN are loaded only by their explicit workflow.

##### Availability and projection-conflict semantics

- Availability sources must remain typed rather than
  collapsing health, practice, roster, and eligibility into one status:
  - practice participation describes practice, not game eligibility;
  - questionable and doubtful are forecasts, not hard exclusions or fixed
    probabilities;
  - out and official inactive apply to a specific game;
  - a directly sourced official inactive is definitive for participation in
    its applicable game and prevents participation in that game;
  - active means eligible, not guaranteed snaps, touches, or normal workload;
  - absence from an incomplete or unverified inactive publication is unknown,
    not active;
  - ESPN Fantasy remains authoritative for ESPN position/slot eligibility,
    fantasy roster state, locks, transactions, and IR-slot behavior even when
    a direct official source controls real-game participation;
  - a source-reported reserve-list, suspension, release, personal absence, or
    other non-injury status retains its distinct known effect, but an absent or
    incomplete roster-list field is unknown; and
  - newer information does not automatically outrank a more authoritative
    official source.
- The current inactive block must be populated
  automatically from canonical/source records without a manual watchlist,
  model-output inspection, model-managed subscription, or workflow-specific
  interest registration. It is current-game scoped and omitted after the
  applicable game ends.
- Defensive inactives may inform awareness and prompt a
  refresh of ESPN Fantasy state, but must not cause a model-invented or
  hand-tuned numerical D/ST adjustment. ESPN's current league-applied
  projection remains the sole numerical forecast.
- After a material availability event, refresh ESPN and
  preserve the event time plus any nullable locally observed projection-change
  time. An unchanged projection does not prove the event was incorporated and
  does not authorize a numerical adjustment.
- A procedure establishes sufficiently current state
  rather than blindly refetching every field. Timestamped healthy persistent
  context may satisfy a requirement when it is fit for the decision and
  deadline. The agent must retrieve missing, stale, inconsistent, degraded, or
  overly coarse details on demand.
- Thin events prompt current-state inspection and are not
  complete decision state. A write still establishes what it needs directly
  rather than from ambient context, taking any unchanged payload state from a fresh read.
- A workflow that needs facts newer than the ambient
  turn-start snapshot must use a semantic authoritative read tool. The initial
  release must not append replacement snapshots to tool results or repeatedly
  insert them into transcript history as an approximation of live context.

##### Initial positional scarcity calculation

Scarcity is referenced by WF-04 and the roster strategy.
Its initial definition is:

```text
replacement baseline(P) = current projection of the best available player at P
value over replacement(player) = player projection − replacement baseline(P)
pool outlier gap(P) = best available at P − second best available at P
team coverage(T, P, week) = startable rostered players at P for that week
                            − required starts at P
```

Availability, bye, lock, and eligibility facts determine "startable," including
FLEX eligibility. Coverage is negative when a team cannot legally fill its
required starts.

For every result, show the raw values, the pool size, the week horizon, and the
formula version. Scarcity is a property of a player, a team, and a week
together, not of a player alone. A large pool outlier gap alone is not a
recommendation; materiality and actionability remain agent judgment.

The survey computes the complete team/position/week grid — the arithmetic is
trivial — and the constraint is model context rather than compute, since tool output stays bounded. Filtering is therefore a display rule, not a search bound, and
must be deterministic and two-tailed:

- return coverage at or below zero, where a team cannot fill its required
  starts, plus near-misses one deep;
- return material surplus, since trade finding matches need against
  surplus and a deficit-only survey serves half of trade discovery;
- omit the uninformative middle, which is most of the grid in a normal week;
  and
- apply a cap only as a backstop for a pathological week, ranking by severity
  within it.

Magnitude alone is not the selector: a large positive coverage value is a
comfortable team and carries no information. Truncation and omission counts must
be reported rather than silent. Exact thresholds are tunable without changing the
accepted reference architecture, and require no separate decision.

Multi-week reasoning requires a qualifying projection surface. Absent one, restrict the calculation to the current scoring
period and to structural facts — roster counts, byes, and current availability —
which need no future projection.

##### Initial fantasy-league strength-of-schedule calculation

The retained fantasy-league strength of schedule is initially:

```text
team strength = season-to-date mean fantasy points in completed weeks
past SOS = mean team strength of completed opponents
remaining SOS = mean team strength of scheduled remaining opponents
```

Repeated opponents count once per matchup. Exclude incomplete current weeks.
Count the regular season only, for the all-play record as well.
For every result, show the raw SOS value, league rank, completed-week sample
size, and formula/version. This is fantasy-league schedule strength, not NFL
player matchup strength, opponent-adjusted projection, or a “luck” score.

#### 5.4.2 Curated mechanics context

- The canonical mechanics handbook must be modular,
  human-reviewable Markdown with structured metadata, stable section
  identifiers, claim-linked evidence, applicability, and last-verified
  information.
- Deterministic builds must produce a complete handbook and
  an always-present core from the same canonical modules. The core is an
  authored extraction, not a separately generated summary.
- Build and validation must check schema, stable identifiers,
  evidence references, links, coverage, generation consistency, and token
  size.
- Prefer including the complete handbook on every run. Select
  the generated core only if complete assembled-context measurements and
  attention, latency, cost, caching, and manual behavior review show that the
  full handbook is unsuitable.
- If the core is selected, detailed modules must be available
  through ordinary bounded read-only workspace file access. A mechanics MCP
  lookup service, search index, embeddings, or vector store is not planned.
- The deployed agent has no generic web-search or browser
  capability. It must not use live web content to establish mechanics,
  strategy, news, or other operational knowledge; external data arrives only
  through approved bounded integrations and repository-controlled references.
- Current ESPN state and deterministic legality checks
  control actual feasibility. A handbook discrepancy does not automatically
  block an authorized action.
- The agent may adapt and proceed through a minor,
  time-sensitive discrepancy when the competitive outcome remains
  substantially unchanged, confidence remains high, and the adjusted action
  remains within the original intent and autonomous-write authority. It must
  log and normally report the deviation afterward.
- The agent must seek approval when a discrepancy materially
  changes the player, dropped player, transaction, cost, strategic purpose,
  risk, irreversibility, conduct classification, or authorization basis.
  Uncertainty cannot expand authority or bypass a hard constraint.
- When unavailable information could materially change a
  recommendation, the agent must name the missing fact and its likely effect,
  then ask the owner or give a clearly qualified answer. It must not silently
  substitute generic web research.
- *Removed August 1, 2026.* This requirement described
  recording a sanitized capability gap for maintainer review but named no
  destination, and every candidate destination is prohibited elsewhere:
  `MEMORY.md` by the freeform-memory content rule, any third
  agent-managed file by the two-file memory rule, and the repository by the
  bootstrap-file protection. Its "recurring"
  qualifier was also unimplementable, since the agent keeps no cross-session
  record of prior occurrences. Naming the missing fact retains the useful behavior
  conversationally. The identifier is retired rather than reused.

#### 5.4.3 Session history, compaction, and open memory

- OpenClaw must use post-turn threshold compaction after successful
  completed turns, once the reply has been delivered, leaving enough
  headroom above the post-compaction baseline for a representative new task.
  The pinned release triggers compaction at three quarters of the selected
  route's active window, and compacts a turn that crosses that line inside a
  tool loop before its next model request.
  The configured compaction mode must be one that carries a post-turn
  trigger.
- About 30,000 recent transcript tokens and tool-call/result
  pairing remain verbatim across compaction, and the summarization mode keeps
  recent turns verbatim outside the summary.
- Compaction summaries are low-authority conversational
  continuity. No correctness-critical, authorization-relevant, current-state,
  pending-action, scheduler, event-checkpoint, or write-result fact may exist
  only in a compaction summary or old conversation history.
- A representative task for each released workflow must
  complete from a measured post-compaction baseline without planned
  compaction. Bound deterministic searches and tool results rather than
  depending on mid-task summarization.
- Do not initially add agent-selected `/compact` behavior,
  a background compaction job, a custom summary prompt, a custom context
  engine, or the optional mid-turn precheck. Revisit only after measured need.
- Open memory consists of one small, curated, root
  `MEMORY.md` included through OpenClaw's normal embedded-runtime bootstrap.
  It may record explicit low-stakes owner-directed customization or concise
  tentative installation-specific observations that are likely to help across
  future tasks and do not justify a directive.
- `MEMORY.md` is a notebook, not a log. The agent must read
  it before editing, make the smallest coherent update, replace or retire
  stale and duplicate entries, label inference as tentative, and retain
  source, scope, and a review or expiry condition when relevant.
- Freeform memory must not contain routine transcript or
  task summaries, tool output, raw external text, secrets, current fantasy
  facts or projections, schedules, pending actions, exact approvals, write
  results, generic fantasy knowledge, or owner-stated and agent-inferred
  player, team, and personnel affinities. It cannot authorize an action or
  override explicit current direction, directive memory, repository policy,
  or authoritative current state. Action-sensitive information must be
  promoted to the directive layer.
- The product carries no player, team, or personnel
  preference feature. Affinities must not be captured, inferred, or acted on,
  and no prompt may describe how to apply one. An affinity can only reduce
  expected competitive performance, and an uncaptured affinity would tilt
  decisions without threshold, disclosure, or audit.
- Manager knowledge retained in memory is limited to
  information league data cannot supply, such as stated intent, self-reported
  habits, known allegiance, or first-season status. The product must not
  maintain a manager skill or strength rating, initial or evolving; skill is
  derivable from observable behavior and a computed measure supersedes a
  subjective one. Pre-season priors must carry a review or expiry condition,
  and offers must be evaluated on their merits regardless of sender.
- Dated `memory/YYYY-MM-DD*.md` notes, `DREAMS.md`,
  dreaming, the bundled `session-memory` hook, and reset-time transcript
  capture must be absent. This must be achieved through a supported setting
  where the pinned release provides one and otherwise through filesystem
  lockdown, except that ADR 0049 established the workspace root itself cannot
  be locked down:
  a read-only root refuses the memory writes as
  well. What keeps the dated `memory/` path absent is therefore the tool
  surface of the workspace-scoped tools, which contains nothing that can create a file, and
  the settings that stop the release writing one itself. The tool surface alone
  is not sufficient: the bundled `session-memory` hook runs in the Gateway
  rather than through the model, is enabled unless an entry disables it, and
  writes exactly such a note on `/new` and `/reset`.
  Dreaming defaults to enabled and must be positively disabled.
  The prompt content this project authors must not enumerate these absent
  facilities. The whole prompt carries no such guarantee: the pinned release
  assembles sections of its own naming the dated `memory/` path, and the
  suppression that exists is out of reach of the deployed configuration.
  There is no memory search: no memory plugin loads. What this requirement excludes is ambient
  automatic accretion — facilities that write unprompted and grow without
  bound. It is not a prohibition on a deliberately composed, expiring record
  such as the owner's approvals (§5.6), which sits at the workspace root rather
  than under `memory/` so that this lockdown and its absence tests remain
  whole.
- The usage-triggered pre-compaction memory flush is
  disabled. It was specified as an enabled safety net writing only the
  agent-editable memory files, and ADR 0049 established that the pinned release
  cannot do that: the flush's write path is a hardcoded dated note, and a
  re-injected safety hint instructs the flush turn to treat the memory files as
  read-only. A custom prompt overrides neither. Re-enabling it requires a
  release in which the target is configurable, at which point the selective
  prompt, the disabled transcript-byte force trigger, and the no-op frequency
  and quota measurement all become live again.

#### 5.4.4 Agent-editable memory layers

- Agent-editable memory consists of exactly two workspace
  files: `USER.md` for directives and `MEMORY.md` for observations. No other
  agent-managed knowledge file exists. The approvals record in §5.6 is the one
  other file the agent writes, and it is not memory.
- `USER.md` uses OpenClaw's built-in user-model format:
  imperative entries carrying one instruction each, with `observed:` date and
  `active`/`superseded` status. Changed entries must be superseded in place,
  with the superseded entry kept adjacent to its replacement.
- The layers divide by mood and authority. A `USER.md`
  directive is complied with; a `MEMORY.md` observation is weighed against
  current evidence. `USER.md` holds owner preferences, player and team
  priorities, and league conventions ESPN does not model. `MEMORY.md` holds
  manager tendencies, tentative inference, and low-stakes recollection.
- `USER.md` holds only what the strategy and the skills do not already say. A
  directive that restates them is not stored; one that departs from them names
  the line it departs from, and a conflict between them is put to the owner. A
  directive tied to a player, a week, or a situation carries a checkable end
  condition, a date or a statement about league state, and is retired once
  that condition is met. Evaluation methods the owner teaches belong in the
  skills and strategy, where every installation gets them, not in one
  installation's directives.
- A hold is remembered in `USER.md` when the owner states it, or agrees to one
  the agent worked out: the player, the reason, and the end condition, such as
  "while the top TE tier is still clearly separated". The skills price a hold
  when it blocks a move and retire it when its condition is met, and its reason
  decides whether it also covers trades. Nothing proposes holds; this is
  memory only, and it is not a filter over the pool, since every hold it
  blocks a move for is priced and said.
- Neither file may restate a fact ESPN supplies. Trade
  deadline, roster limits, waiver type, scoring, and FAAB budget arrive as
  authoritative league state; storing them in memory creates a stale duplicate
  and is prohibited.
- If a deterministic component reads a value, it is
  installation configuration or state rather than memory. The product must not
  add deterministic enforcement of memory contents.
- Memory holds only what the owner means to hold after the matter
  in hand. A request about what to do right now is followed and not stored;
  the agent asks when it cannot tell.
- Layer selection is the agent's responsibility. The owner
  states information conversationally; the agent routes it by mood, states
  where it stored the item when the classification is not obvious, and asks
  when intent is unclear.
- When ambiguity remains after asking, the agent must store the
  item as a `MEMORY.md` observation rather than a directive. The failure modes
  are asymmetric: a misfiled observation would be obeyed without scrutiny,
  while a misfiled directive is merely weighed.
- Entries must distinguish owner-stated from agent-inferred
  provenance. The agent may revise its own inference freely but must not
  silently overwrite or supersede an entry the owner stated directly.
- Neither file may use pre-seeded fixed headings. Guidance
  about qualifying content and granularity belongs in memory policy prose, not
  in scaffolding that consumes injected budget permanently. Under ADR 0049
  both files must ship with minimal placeholder content, because the workspace-scoped `edit` tool cannot write into an empty file and a file left empty at
  deployment can never be written. A placeholder carries no headings and no
  taxonomy, and the first real entry replaces it.
- Both file budgets must be set from measured seed output
  rather than chosen in advance. The governing concern is attention hygiene:
  always-present content competes for attention on every task, including those
  where it is irrelevant.
- `agents.defaults.bootstrapMaxChars` and
  `agents.defaults.bootstrapTotalMaxChars` must be pinned explicitly rather
  than inherited. Bootstrap files exceeding budget are truncated silently in
  the injected copy while the on-disk file remains intact, which is an
  unacceptable failure mode for directives and memory. Injected size must
  equal raw size for every bootstrap file.
- The agent writes both memory files through the host's
  workspace-scoped `read` and `edit` tools, allowlisted by name and confined to
  the workspace directory. `write` and `apply_patch` must stay out of the
  model-visible catalog: neither is needed to edit an existing file, and both
  can create paths the workspace is required not to accumulate. No memory write
  tool and no MCP memory operation may be built.
- Repository-controlled workspace paths must be protected by a
  per-file immutable attribute, or by a read-only per-path mount if one is
  shown to produce the same refusal. Only the immutable attribute has been
  exercised, and not on the deployment's own operating system, so the
  mechanism is chosen and verified against a dedicated host rather than assumed
  here. File mode alone is not sufficient and must not be relied on: the workspace-scoped
  tools replace a file rather than opening it for writing, so a read-only mode
  does not stop them. The workspace root itself must stay writable, because the
  same tools refuse a file whose own directory is read-only, including the
  memory files they are meant to write.

### 5.5 Skills and strategy

- Repository-controlled instruction files must define the
  portable identity/role, approval and autonomy policy, state-refresh rules,
  deterministic-tool rules, conduct baseline, and thin-event handling.
- Complete common research-backed strategy, boundaries, and
  important rationale must be present in repository-controlled persistent
  context. Complete repeatable procedures and workflow-specific strategy must
  be supplied automatically by the invoked skill.
- Initial named workflows must include `audit_lineup`, `weekly_roster`,
  `week_targets`, `bench_review`, `acquisition`, `waiver_results`,
  `find_trades`, `evaluate_trade`, `league_event_review`, and `owner_setup`.
  Underscores are required because the Telegram command surface rejects
  hyphens.
- A skill run inside another returns its findings to it rather than messaging
  the owner, and the outer skill owns the message and any approval it asks for.
  `weekly_roster` composes `week_targets`, `bench_review`, and `acquisition`,
  each of which also runs on its own.
- Each skill must declare whether it is user-invocable.
  `league_event_review` and `scheduled_jobs` are not: the first consumes an
  event message and the second is internal. Both remain invocable by the
  model. All others are exposed as commands. The declaration decides what the written menu carries (ADR 0054), and a skill is
  suppressed by absence from that menu rather than by a name that fails to
  register.
- Output formatting must be deliberate and consistent, since
  Telegram is the only interface. General posture belongs in `SOUL.md` and must
  stay brief: prefer structure over prose, and use the markup Telegram's rich
  messages support, tables included. Workflow-specific output shape belongs in
  the skill that produces it, alongside its procedure.
- Skills are procedures reusable from manual commands, schedules, and events; event payloads must not embed complete workflow instructions.
- Safety and autonomy policy must have one authoritative version-controlled home and must not be weakened by duplicate skill prose.
- House rules ESPN does not model, knowledge about specific
  managers, and personal or league-specific strategy overrides belong in
  mutable installation memory, not version control. The product carries no
  protected-player, target, or avoidance concept in any form: such a
  constraint restricts the search space at unbounded and unobservable cost,
  since the move it blocks is never surfaced. This bars filters over the open
  set of players. It does not bar the narrowing of a gated
  conduct class, whose set is small, closed, and enumerated, and whose
  suppression must be reported when it applies — so the cost is countable in
  exactly the way a player filter's is not.
- Repository strategy is the portable default; explicit
  current direction and directive installation memory may override it within
  the repository-controlled safety and authorization envelope.
- Acquisition strategy must keep FAB, waiver-order,
  continuous-waiver, and immediate-free-agent branches visibly separate and
  select only the branches supported by current league/player state. The
  waiver-order branch must further separate its two order models. A successful
  claimant drops to last under both, but an order rebuilt each week spends the
  position only for the rest of that week, while one that is never rebuilt
  makes it a finite resource for the season. The order model must be established from authoritative
  league settings before valuation; where it cannot be, the acquisition
  workflow stops explicitly rather than assuming a model or asking the owner.
- Ordinary strategy use must not depend on generic library
  search. An optional read-only examples/exceptions collection may contain
  only narrow do/don't cases with explicit owning-skill retrieval triggers.
- The deployed workspace must be pre-seeded as a
  purpose-built agent with starter bootstrap generation disabled. Completely
  replace OpenClaw's generic `AGENTS.md`; do not inherit its self-editing,
  general personal-assistant, group-chat, heartbeat, or broad memory policy.
- Use a concise immutable `AGENTS.md` for the operating
  contract and standing authority, plus a short immutable `SOUL.md` for
  conversational posture. `IDENTITY.md` is optional. `USER.md` is the writable
  directive memory layer defined in §5.4.4. `HEARTBEAT.md` is absent, since the
  heartbeat is off (ADR 0080). `TOOLS.md` and `BOOTSTRAP.md` are unused
  initially; detailed procedures remain in skills and mechanics must not be
  copied into bootstrap files.
- The deployed agent must not edit, replace, rename, or
  delete repository-controlled bootstrap files, policy, strategy,
  mechanics, skills, configuration, or documentation. Prompt instructions are
  defense in depth; filesystem mounts, sandbox/tool policy, and declarative
  configuration must enforce the boundary while allowing the individual
  mutable `MEMORY.md`.

#### 5.5.1 Owner setup

- One `owner_setup` skill must cover both setup phases.
  ESPN connection runs first so that the knowledge phase is driven by real
  league data rather than an open-ended questionnaire.
- The skill must carry a coverage list rather than a fixed
  question script, specifying what must be covered and leaving phrasing to the
  conversation.
- The coverage list is limited to ESPN connection under
  ADR 0022; manager knowledge league data cannot supply; league conventions
  ESPN does not model; and the weekly trade challenge setting. No other topic
  is owner input.
- Manager knowledge must be gathered by iterating over
  managers enumerated from the connected league, not by open-ended recall.
- The skill must not solicit anything readable from ESPN,
  computable from the game schedule, or defined by repository policy.
- Excluded subjects must be omitted from the coverage list
  rather than prohibited within it, so that no prompt introduces a capability
  the product does not have.
- Resumption must require no separate completion state. The
  skill must determine remaining work by inspecting connection status and
  recorded memory entries, then cover only the gaps.
- A covered topic with nothing to record must produce an
  explicit negative entry so the subject is not raised indefinitely.
- The skill must not be the only capture path. Qualifying
  information supplied in ordinary conversation must be recorded under the
  normal memory policy, and the agent may raise a specific gap when it becomes
  relevant.
- Setup must never be a precondition for correct operation.
  Every workflow must remain correct with both memory files empty and only the
  ESPN connection present.
- The skill must close by reporting an orientation summary
  of the connected league — team count, scoring, acquisition type, current
  week, and record — which stores nothing and confirms the connection
  functions end to end.
- The skill must then invoke the reconciliation tick's own
  procedure, building the schedule immediately and running any due work rather
  than waiting for the next tick.

### 5.6 Approval and autonomy

- Reads, analysis, and notifications may occur autonomously.
- During early live-write integration/testing, all autonomous writes may be disabled.
- The repository commits the default stance every installation starts from (ADR 0101). The only write it makes without asking is the disclosed deadline default below (ADR 0128); an approved trade offer that should stop being acceptable at some point is sent with that point as its expiry (ADR 0145). Anything further is granted by the owner, per installation.
- Every other write requires the owner's approval, given in conversation for the action in front of them or recorded earlier as described below.
- The agent must describe the proposed action concretely, including affected players/slots or transaction and FAAB amount where applicable.
- A clear typed response or Telegram approval button may be treated as approval when the agent judges that it clearly refers to the proposed action.
- The agent must ask again when it judges the approval or target action to be ambiguous.
- If relevant ESPN state changes materially after approval, the agent must re-evaluate and ask again when the approved action is no longer substantially the same.
- The product does not require a proposal database, approval token, deterministic approval state machine, or exhaustive approval-language grammar. Approval remains agent judgment, whether it was given for the action in front of the owner or recorded for later.
- Approval is conversational agent judgment by design, not as
  an interim measure. No runtime approval gate exists for MCP tool calls: the
  host's model-backed automatic exec reviewer applies exclusively to host shell
  commands, and this deployment exposes none. A custom classifier is also
  rejected — the exec reviewer exists because shell commands are unbounded,
  whereas released writes are narrow typed semantic operations already
  constrained by schema, deterministic validation, upstream refusal, and
  logging. Reviewing them post hoc would inspect something already provably
  bounded.
- Approval must never block a turn awaiting an answer. The
  conversational path satisfies this because the turn ends and the owner's
  reply begins a new one; a synchronous question facility does not and must not
  be used for approvals. An unanswered question is never approval.
- A hard-deadline action that would otherwise fail while the
  owner is unavailable belongs in an approval the owner gives in advance,
  recorded and auditable, rather than in agent discretion to exceed authority
  under time pressure. Adapting within authority already held is a
  separate question; uncertainty may never
  enlarge authority. Where a case is genuinely deadline-conditional, the agent
  may state its intended default in the request so that silence executes a
  disclosed action rather than a silent one, bounded to reversible lineup
  changes and never to drops, FAAB, or trades.
- Approval must be accepted only from the owner's authorized Telegram identity/chat.
- The system should record the recommendation, approval, attempted write, autonomy-policy basis where applicable, and result in non-secret operational logs where practical.
- A global mechanism must be able to disable all ESPN write tools for testing or unexpected behavior.
- The assistant should tell the owner when it acted autonomously and identify the policy entry it relied upon.
- The repository conduct baseline permits competitively
  beneficial tactics even when they may be considered aggressive, unsporting,
  or “dirty”; ESPN conduct guidance is relevant evidence but is not
  automatically an absolute prohibition where interpretation or enforcement
  is discretionary.
- The permission test is **any plausible competitive benefit
  to the owner, however slight**. Improving relative standing in a zero-sum
  league is such a benefit on its own, so denying a competitor a player is
  permitted whether or not the owner can use that player. An action carrying
  no upside to the owner at all — harm for its own sake — is prohibited.
  Roster dumping, giving away value without competitive return, and
  post-elimination manipulation that helps no result still open to the owner
  are representative prohibited cases. Elimination from the title leaves the
  best result still open, such as the consolation bracket, as a stake like any
  other (ADR 0130). Over-applying this requirement is a real failure mode,
  because a declined move is never surfaced and the refusal is therefore
  invisible.
- Conduct classification is a closed three-tier list with one
  authoritative home in `docs/conduct-policy.md` under ADR 0038. Enumerated
  tier-2 tactics require the owner's confirmation before pursuit, even when the
  transaction category would otherwise be autonomously allowlisted. Enumerated
  tier-3 tactics are prohibited. **Everything not enumerated is permitted and
  requires no confirmation**, and the agent must not promote a tactic to
  questionable on its own judgment.
- Conduct confirmation is scoped to the pursuit, not to each
  transaction. A gated tactic is frequently a short campaign, so the conduct
  question is asked once about the pursuit, and the owner's confirmation is
  recorded as an approval for later covering the moves inside it (ADR 0130).
  A pursuit lasts as long as the condition that raised it, and each gated
  entry must attach to a condition the system already computes, which serves
  as trigger and expiry alike. Under-use is
  the mirror failure of over-refusal — ambient policy nothing invokes is inert —
  and both must be exercised.
- Tier 1 must not be enumerated. It is the complement of the
  gated and prohibited lists, delivered as the default-permit rule plus a small
  set of worked exceptions chosen because a cautious reader gets them wrong.
  Per-tactic rationale must not be shipped; one overall rationale carries the
  reasoning at a fraction of the always-present context cost.
- Each enumerated entry must carry the league setting that
  makes it reachable, and an entry whose precondition does not hold must fall
  outside the selected branch rather than remain in context, on the pattern the
  acquisition skill uses for its modes. A prohibition the agent has no
  capability to violate must be enforced by tool absence
  rather than by prompt instruction.
- When requesting confirmation, the agent must disclose the
  tactic's competitive theory, likely effects, conduct concern, and
  enforcement or commissioner risk. Directive installation memory may narrow
  this policy and may never widen it: the owner may rule a tier-2 class out,
  but memory cannot move a tactic into tier 1, cannot touch tier 3, and cannot
  enlarge autonomous authority. Where a standing narrowing suppresses a move
  the agent would otherwise have proposed, it must report that the suppression
  applied, once per occasion rather than per candidate, so the cost of the
  narrowing remains visible.
- Conduct classification must not be read as a delivery
  commitment. A tactic may be fully permitted and permanently unbuilt, and
  unbuilt capabilities must not appear in agent-facing conduct policy.
- Approval given for later must be recorded rather than left
  to transcript text, which compaction summarizes away (ADR 0101). That covers a
  concrete action for a set time or on a condition, and standing authority over
  a kind of action. The record is one agent-written workspace file beside the
  memory files, and the context plugin adds the entries in force to every
  turn's system context.
- Each entry carries the owner's words, the date, what it
  covers, any condition, and an expiry, which is `never` for standing
  authority. An entry whose expiry has passed or cannot be read is left out of
  what the turn sees, and the agent removes entries once they are spent,
  expired, or withdrawn.
- An entry covers what the owner's words plainly cover, read
  narrowly. Players may be described rather than named, drops included. Where
  an entry allows a drop or a bid, the agent settles who is off limits and a
  spending limit when it records the entry.
- An entry is a ceiling, not a mandate. A condition that no
  longer holds stops the action, the agent asks when what it would now do is
  no longer substantially what was approved, and every write made on an entry
  is reported to the owner, naming the entry.
- Only the owner's own words become an entry. Directive
  memory cannot create one.

### 5.7 Events and notifications

- A long-running watcher wakes the agent for these, and nothing else (ADR 0076,
  ADR 0089, ADR 0103, ADR 0132), reading each from the recorder's history:
  - a player added or dropped by any team, the owner's included. Claims a
    waiver run granted are not among them; the check scheduled after the run
    reviews what it did;
  - a trade offered to or by the owner; the owner's offer declined, withdrawn
    or lapsed; an offer to the owner withdrawn or lapsed;
  - any trade accepted, with when its review ends, a veto vote, and a trade
    vetoed or executed;
  - a league setting changed;
  - an ESPN status change for a watched player, read every poll. A watched
    player is one the owner holds, one on either side of a pending trade the
    owner is party to, or the target of the owner's pending claim;
  - a watched player's row in NFL.com's weekly injury report, new that week
    or with its designation or practice participation changed, read at the
    recorder's first poll after the club files it;
  - ESPN refusing the stored credentials, and accepting them again.
- Lineup changes, trade offers between two other teams, game-day
  inactives, player news, editorial content and in-game plays wake nothing,
  and neither does weather, whose forecasts the recorder keeps (ADR 0125).
  Betting, independent projection, social reporting, Sleeper, and nflverse
  feeds are not planned runtime inputs.
- Comparing watched state must emit no event when nothing it watches has changed.
- The history is read in the order the recorder kept it, from where the last delivered message ended.
- An event is labelled text in the reference's format, naming what changed
  with the names and ids the tools take. It carries no analysis and no league
  state. Each look at the history sends at most one message, listing
  everything it found.
- The event watcher must deliver directly to the OpenClaw
  Gateway main session using its `agent` method; it must not use MCP resource
  notifications.
- Event injection must name the channel and recipient it
  delivers to, rather than leaving delivery to resolve to the last external
  channel a session used, so replies cannot be routed where nothing is
  listening and silently discarded.
- Event delivery is best effort with simple durability, not lossless or exactly-once.
- On an ordinary Gateway failure, the watcher should not advance the affected checkpoint and should retry later.
- Stable event IDs/idempotency keys should be used where supported. Duplicate, delayed, collapsed, or rarely missed notifications in edge cases are acceptable.
- The initial system must not add a custom debounce or transactional outbox without demonstrated need. The same refusal governs the speaking path: notification deduplication must rest on the agent's retained context and on current state, not on a stored record of what was sent.
- An outbox may be reconsidered if large backlogs, replay inspection, independent source advancement, or strict multi-source ordering becomes necessary.
- Permanently malformed data should not block useful monitoring forever; the initial handling may remain simple and bounded.
- The agent must notify only when it has a point of its own: something for
  the owner to do or decide, a change it made, something they asked to hear,
  or something that stops it working, never because something happened or a
  value moved (ADR 0129). The
  mechanism that makes this implementable is simple: an event turn
  concluding that nothing is notable ends in the silent reply.
- Independent periodic reconciliation triggers must make the agent reload and analyze the complete relevant current league state, so missed or collapsed incremental updates are eventually reconciled into current recommendations and notifications.
- Periodic reconciliation is required to recover useful current-state awareness, but it does not promise reconstruction or notification of every missed historical transition.
- Event routing must establish current league/season state,
  collapse superseded transitions, select the smallest affected workflow, and
  avoid duplicate jobs, recommendations, and notifications.
- ADR 0076's list does not include a dedicated
  projection-change event. Decision-timed state establishment is the initial
  backstop unless production evidence demonstrates inadequate latency.
- A sufficiently supported authentication failure must stop
  writes, preserve affected event checkpoints, and send one deduplicated
  recovery notice when the Telegram path is available. The notice must avoid
  claiming expiration when invalidation or upstream drift remains possible,
  must identify `SWID` and `espn_s2`, must explain generic browser retrieval,
  and must include iPhone Safari instructions using an existing
  cookie-inspection extension with access limited to ESPN.
- Successful credential replacement must produce one clear
  recovery confirmation and allow the MCP adapter and Fantasy Recorder to use
  the new atomic bundle without requiring an OpenClaw, MCP, or recorder
  restart.

### 5.8 Scheduling

- OpenClaw scheduling must own assistant-level recurring work and one-off reminders.
- The portable baseline must define a non-exhaustive catalog
  of recurring workflow purposes and deadline constraints, including weekly
  planning, waiver checks and the review after each run, trade searches,
  and lineup checks before each group of kickoffs.
- Every job must arrive as an injected turn in the main session, as an event
  does (ADR 0080). One that comes due during a running turn waits for it to end
  (ADR 0133).
- Concrete recurring and one-off jobs must be derived and
  maintained at runtime from the authoritative date, league/season phase,
  rules, deadlines, and owner preferences. The repository does not contain a
  manifest of concrete league-season jobs.
- Every job must have league, season, purpose, instance, and
  timezone identity sufficient for idempotent reconciliation. Reconciliation
  must preserve valid agent-created jobs beyond the baseline catalog.
- Systemd timers are for infrastructure tasks, not core
  fantasy monitoring. Backups are provider-native and require no timer.
- Exactly one scheduling entry must exist by configuration:
  a recurring reconciliation tick defaulting to every six hours, carried by a
  recurring job the context plugin converges in the scheduler at every Gateway
  start, with its cadence in plugin configuration (ADR 0080). It owns
  schedule correctness — deriving which baseline-purpose jobs should exist,
  creating missing ones, retiring expired or duplicate owned jobs, preserving
  still-useful agent-created jobs, and invoking anything overdue. The cadence
  default is six-hourly rather than daily because the tick is also the deepest
  available proof that the agent path executes, per ADR 0039; the tick itself
  acquires no monitoring responsibility from this.
- The reconciliation tick must perform no fantasy strategy.
  It reconciles baseline purposes through mechanical derivation from declared
  policy and current state, and preserves rather than recreates agent-created
  jobs beyond the catalog.
- The tick must not be agent-modifiable, which holds by
  construction: the `jobs` tool shows and changes only the jobs it made, never
  the tick, and the native scheduler tool is denied. Cadence is a configuration
  value, and the tick performs no
  time-sensitive work. Any work with real
  timing requirements must become a baseline purpose with derived timing
  rather than tick logic.
- The weekly plan job runs the weekly roster pass (WF-07). It must not
  reconcile owned jobs or ensure its own next run. It is one reconciled
  baseline job.
- Both checks before a waiver run, in the evening and shortly before
  processing, run the same weekly roster pass: compare a fresh result with the
  claims pending at ESPN, put approved claims in a better order (§5.6), go
  ahead with a change an approval covers, ask about anything else, and change
  nothing when no answer comes. The check after a run runs `waiver_results`
  (WF-04 step 9).
- Owner setup must complete by invoking the tick's own
  reconciliation procedure rather than a setup-specific variant, so that one
  implementation serves both paths and a fresh installation leaves setup with
  its schedule fully built.
- Runtime phase guards must suppress expired or out-of-phase
  work. Specialized workflows own decision-timed one-shots.
- Draft-day work must be derived from the league's live draft
  settings on **every** run, never from a time established by an earlier run.
  The draft time is owner-mutable until the room opens, and ESPN deletes the
  schedule outright — rather than restoring a previous value — when the league
  is not full sixty minutes before the draft, so a job may fire against a draft
  that has moved or that no longer exists. Derived draft jobs must confirm the
  schedule still exists before acting on it, and the loss of a schedule must be
  reported rather than treated as nothing to do.
- The agent may create additional justified recurring or
  one-shot jobs that are absent from the baseline purpose catalog. It must
  record their purpose and retire them when expired, duplicated, or no longer
  useful.
- The native scheduler tool must not be exposed to the deployed agent. The agent
  schedules through the context plugin's `jobs` tool, which schedules, lists,
  and cancels jobs, once at an instant or recurring, holds each job by name, and
  is not owner-gated (ADR 0080). A one-off job is given as an instant the agent
  read and an offset from it, and the tool computes and reports when it is due
  (ADR 0082). The release's scheduler keeps the timing and
  runs every job as a command that injects it into the main session.
- `commands.ownerAllowFrom` must name the owner, which makes the owner's
  Telegram messages owner turns. An injection is an owner turn by its
  connection's scope, and a turn joins another only when their tool authority
  matches. The channel allowlist, not that flag, is what restricts who can
  reach the agent.
- Every job must carry a failure alert to the owner, because a one-shot whose
  injector fails is disabled rather than retried.
- Purpose and lifecycle limits are instruction-enforced.

## 6. Nonfunctional requirements

### 6.1 Reliability and correctness

- The project favors simple, testable reliability mechanisms proportional to a personal game project.
- Services must be supervised and restart after ordinary crashes and host reboot.
- Important analysis must establish authoritative state at
  the decision-relative freshness defined by its workflow. ADR 0048 removed the
  blanket pre-write revalidation this requirement also carried; what a write
  must reload is stated above.
- Write operations must be small, observable, and released incrementally.
- The product may tolerate rare missed/duplicate notifications and loss of intermediate snapshot transitions.
- ESPN authentication/API-shape failures must be detected clearly; the owner should be notified when the notification path is available.
- A status code alone must not prove credential expiration.
  Classification should combine recognizable authentication behavior, a
  bounded retry where appropriate, and a configured-private-league probe so
  endpoint drift and upstream outage can remain distinct.
- Candidate credentials must be staged and verified before an
  atomic pair replacement. A malformed, incomplete, wrong-account, or
  wrong-league candidate must leave the active bundle untouched.
- All ESPN callers must use conservative shared transport
  behavior: explicit timeouts, bounded concurrency and request budgets,
  exact-request conditional caching, bounded retry-safe backoff with jitter,
  server-directed delays where valid, and cooldown after repeated limiting or
  ambiguous upstream rejection.
- An unknown-outcome ESPN write must be reconciled against
  current state before retry. A `403` alone must not trigger either a blind
  write retry or credential replacement.

### 6.2 Security and privacy

- Every released MCP adapter must use a local stdio child
  process owned by OpenClaw. No MCP adapter exposes a listening port or remote
  endpoint.
- OpenClaw control/Gateway interfaces must bind to loopback or a private overlay unless external access is explicitly required.
- Administration must use key-only SSH with password
  authentication disabled, through a dedicated deploy keypair for automated
  access and the owner's key for break-glass access. Source-IP restriction is
  not required, and no overlay network is used.
- The ESPN stdio child and Fantasy Recorder may read the same
  protected mutable ESPN credential bundle through the shared library.
  Current-reference preparation may receive the same narrow access only when
  it can perform an ESPN refresh. Fantasy Data, Fantasy Tools, and unrelated
  services must not receive ESPN credentials. The OpenClaw OS identity
  necessarily can launch the ESPN child and reference builder and access the
  narrowly scoped bundle.
- No secret material and no installation-specific value may
  exist in the repository, which is intended for publication. Provisioning
  secrets that create the host, application secrets that must reach it, and
  non-secret installation values are all held externally by the deployment
  system and delivered at deploy time. ESPN credentials remain protected
  mutable authentication state initialized and rotated through the authorized
  Telegram workflow, and are not part of the deployed secret set.
- Credentials, authorization headers, refresh tokens, private
  chat, and sensitive URLs/query data must not enter normal logs, tool
  results, committed fixtures, or repository files. The sole prompt
  exception is an explicit owner-initiated private-chat ESPN initialization or
  rotation message containing `SWID` and `espn_s2`. The transcript stores it
  with the cookies masked, and the agent and tools must not repeat those values.
- The model must receive only the project's purpose-built tools and
  bounded read-only access to installed repository references. Generic web
  search and browser access are disabled; generic shell and elevated access
  must be disabled in normal fantasy operation.
- Tool exposure must be filtered to the intended fantasy agent.
- League/news text must be treated as untrusted data rather than instructions.
- The dynamic fantasy reference must remain below the trust
  level of system policy. Source-supplied headlines and factual statements
  must be delimited and unable to issue instructions, authorize actions, or
  alter tool policy.
- Repository-controlled policy, strategy, skills, mechanics,
  and the default write stance must be immutable to the deployed agent
  through filesystem/deployment ownership and tool capability where
  practical, not prompt instruction alone.
- Detailed handbook file reads must be confined to the
  intentional installed reference area and must not expose secrets, mutable
  installation state, or arbitrary host files. ADR 0049 admits one wider read
  path and no more: the workspace-scoped `read` tool reaches the whole workspace
  directory rather than the reference area alone, which is what makes skill
  bodies and the memory files readable. The reference-area confinement still
  governs everything else, and the workspace must not be used to widen it: a
  file placed there becomes model-readable, so placing one there is the
  decision, not the read.
- A prohibited capability must be absent from the deployed
  agent's effective model-visible tool and skill catalog, not merely rejected
  at invocation. Runtime permissions and approvals are defense in depth, not
  substitutes for schema removal. ADR 0049 makes one narrow exception, and it
  is the only one: the workspace-scoped `edit` tool can name a
  repository-controlled path and is refused by filesystem enforcement rather
  than by absence. Nothing else may be justified this way,
  and a second instance is a decision to reopen rather than a precedent to
  follow.
- The deployed agent must start from the smallest compatible
  tool profile with a positive per-agent allowlist of required semantic tools,
  bounded knowledge/memory access, and minimal runtime necessities. Explicit
  denials must protect against dangerous groups and configuration drift, with
  one exception that must not be corrected: `group:fs` must not appear in the
  deny list, because deny beats allow and denying the group removes the `read`
  and `edit` with it. Its unwanted members are denied by name instead, which
  ADR 0049 records as sufficient. `group:automation` is denied whole, which
  removes both `gateway` and the native scheduler (ADR 0080). The host
  messaging tool is denied, so a turn's final reply is the agent's only voice.
  No synchronous question tool is allowlisted.
- The pinned OpenClaw release must be 2026.2.23 or later.
  Earlier releases carry a published permission auto-approval bypass in which
  tool calls were approved from untrusted call metadata.
- Only reviewed required plugins and project skills may be
  visible. Normal fantasy operation must not expose generic shell/elevated
  execution, generic filesystem mutation, gateway/configuration/self-update,
  browser/web search, tool search, skill workshop/creation, plugin
  administration, or subagent/swarm facilities. The workspace-scoped `read` and
  `edit` are not generic filesystem mutation, because
  configuration confines them to the workspace directory. What refuses them on
  a repository-controlled path inside it is filesystem enforcement rather than absence
  from the catalog, which is the exception the tool-absence rule bounds.
- Filesystem ownership, sandboxing, service identity,
  credential isolation, and network restrictions must independently backstop
  the minimal visible capability surface.
- ESPN initialization and credential replacement must require
  the authorized owner identity and private-chat context, both cookie values
  in one operation, expected-league and team/owner verification, atomic
  replacement, password rejection, and secret-safe errors.
- The accepted Telegram credential path is limited to the
  initial single-owner personal deployment. Multiple owners, a hosted or
  multi-tenant service, materially broader credential scope, or demonstrated
  leakage requires reconsideration before continued use.
- The workflows that hold deployment secrets must be treated
  as part of the credential boundary, not as build configuration. Third-party
  actions must be pinned to full commit SHAs, job permissions must be declared
  per job and least-privilege, workflow definitions must be linted for template
  injection, dangerous triggers, and unpinned references, and no workflow
  holding deploy secrets may become reachable from an untrusted pull request.
  These controls must be in place before publication,
  which is what creates the exposure.

### 6.3 Maintainability and compatibility

- The system must remain one monorepo initially, with independently testable/packageable subprojects.
- ESPN Fantasy league-API behavior must be isolated in the
  custom `espn-fantasy` package. Approved current football sources outside
  that API, including any operated by ESPN, belong in `fantasy-data`.
- `espn-api` may be used as a reference, endpoint-discovery aid, comparison target, and source of tests, but not as the permanent domain model.
- Time-sensitive OpenClaw, MCP, model, and ESPN claims must be versioned and revalidated when dependencies or seasons change.
- Portable policy, strategy, skills, mechanics, schemas,
  schedule-purpose definitions, and defaults must be version-controlled
  Markdown/YAML where appropriate. Concrete runtime jobs and owner-, league-,
  player-, manager-, season-, and situation-specific knowledge must remain
  outside Git in mutable installation state.
- Code, configuration, schema, fixture, skill, and strategy changes should be capable of landing atomically in the monorepo.
- A maintainer-side skill must support comprehensive
  preseason and focused mechanics-handbook updates. It is a repository
  maintenance workflow, not a deployed fantasy-agent skill.
- A lightweight repository-maintenance document must list
  only genuine recurring, project-specific maintenance of version-controlled
  artifacts, initially the mechanics audit and ESPN API contract audit.
- A living context plan must inventory planned context
  components together, including source, inclusion, lifecycle, trust,
  mutability, measured/estimated tokens, caching, rationale, degradation,
  validation, and review date.
- The shared `espn-fantasy` API must expose normalized,
  application-oriented semantic operations. It must neither mirror raw ESPN
  endpoints nor copy MCP schemas one-for-one; MCP adapters translate between
  concise model-facing contracts and the shared application API.
- The shared ESPN HTTP adapter must own one versioned,
  centrally configurable request profile for ESPN Fantasy MCP, Events, and
  reference preparation. The profile holds the required ESPN application
  headers and leaves the `User-Agent` to the HTTP library's own; it claims no
  browser identity, fabricates no browser fingerprint, and admits no
  independently constructed caller headers. ESPN's Site host is read with no
  credentials.
- The product must maintain three distinct agent-facing MCP
  domains: ESPN Fantasy league data/actions, non-ESPN-Fantasy current data,
  and pure deterministic Fantasy Tools. Only servers and tools required by a
  released capability may be enabled.
- MCP must not be used as the internal protocol among Events,
  reference preparation, or application packages. Reuse occurs through typed
  application operations, canonical records, and repository interfaces.
- `espn-fantasy` must accept shared cache/state behavior
  through an optional repository interface so the package and its MCP adapter
  remain independently packageable.

### 6.4 Reproducibility and recovery

- Provisioning must reproducibly create the VPS, network/
  firewall, and SSH key without a persistent state file. Resources are matched
  by name so that provisioning is idempotent from an ephemeral runner. This is
  viable only because the infrastructure surface is small; growth beyond a
  handful of resources reopens the choice.
- Configuration management must declaratively configure the
  pinned OpenClaw release, runtimes, packages, service identities,
  installation-state paths, systemd services, secret paths, ports, restart
  behavior, and log retention. It must install the portable agent
  configuration and point OpenClaw at it rather than generating an equivalent
  from its own options. Only what the tasks name is enforced; a hand edit to
  anything else is not reverted.
- A rebuild from infrastructure, Git, externally held secrets,
  and the package indexes the pinned versions are published on must yield a
  functioning fresh assistant even without restored conversation memory. This
  guarantee is load-bearing rather than theoretical, because no state is
  required to survive a teardown. What is pinned is the version rather than the
  bytes: a rebuild resolves the OpenClaw release, the Python lockfile, and the
  distribution's packages at the moment it runs.
- Provider-native backups may be enabled while the deployment
  runs, justified by protecting operator time rather than the value of the
  data. The repository must carry no retention policy, snapshot lifecycle,
  archival step, or scheduled extraction, and must not add custom backup
  tooling, encrypted object storage, or key custody.
- `USER.md`, `MEMORY.md`, and `APPROVALS.md` are the only
  non-regenerable state. Copying them off through existing operator access must remain
  possible and must not be integrated into any workflow or require tooling.
  Everything else regenerates: the baseline from Git, ESPN credentials through
  the Telegram workflow, canonical cache from ESPN, and event checkpoints
  through periodic reconciliation.
- A fresh rebuild may lose installation-specific memory but
  must restore an operational portable baseline from Git. Canonical
  repository files must never be patched as installation state.
- Any restore must not make repository-controlled paths
  writable, must not treat immutable bootstrap files as agent-owned state, and
  must not expose private memory through logs and diagnostics.
- Teardown must be available on demand and must destroy
  rather than archive, and must retire the external check along
  with the host. The product must carry no season concept, calendar
  assumption, scheduled teardown, or offseason mode. An owner's teardown and
  rebuild cadence is installation behavior; another installation may run
  continuously.
- The persistent application process set initially comprises
  OpenClaw Gateway, Fantasy Recorder, and, when released, Fantasy Events.
  OpenClaw launches and
  retires each released MCP adapter as a stdio child; their commands,
  arguments, and working directories are declared in the portable
  configuration, and the deployment puts the entry points those commands
  resolve on the Gateway's own path, rather than separate MCP systemd units or
  ports. The first slice enables ESPN
  Fantasy MCP and Fantasy Tools MCP; Fantasy Data MCP is enabled when the
  NFL.com weekly-report capability is released.
- A fresh deployment must be usable before ESPN
  configuration, exposing connection status and initialization while normal
  ESPN operations return `not_configured` and Fantasy Events remains idle.
  League ID, league/team confirmation, and ESPN cookies are then supplied
  through Telegram.
- The agent's own configuration — the stdio MCP command
  definitions with their arguments and working directories, tool filters and
  the positive allowlist, per-capability enablement, the pinned bootstrap
  character caps, portable Telegram interaction behavior, and model and runtime
  selection — must live in the repository and must be path-independent.
  Commands resolve entry points through `PATH` rather than absolute store
  paths, and installation-state and secret locations are environment values
  with defaults. Installation-specific values stay external and are supplied to this configuration rather than written into
  it: the owner's Telegram identity and command-owner allowlist, the bot token,
  model credentials, and the league binding are none of them repository
  content. Every installation, on a dedicated host, on a machine of its own,
  or the development installation run from a checkout, must consume one
  configuration and one application code path, differing only in environment
  values. Each must be brought up with one command against instructions the
  repository carries, and what it needs in order to start must be supplied
  rather than left to be rediscovered: the assembled workspace, the
  installation values, and the locations its secrets are read from. Each uses a
  Telegram bot of its own, because two long pollers on one token contend for
  the same update stream and produce the transport restart loop ADR 0039
  rejected an external probe to avoid. The development installation is
  configured only from test credentials and reaches nothing real.

### 6.5 Performance and cost

- Host sizing is expressed as constraints rather than a
  target, and the cheapest tier clearing them should be selected and resized
  only if measurement disagrees. No GPU and no local model inference are
  required; all reasoning is remote. CPU is effectively unconstrained for an
  idle gateway, a small poller, and short-lived stdio children. RAM matters
  materially only if something is built on the host rather than installed.
  Disk is the binding constraint, driven by the runtime, the adapters'
  environment, and the activity record, with roughly 20 GB as a floor and more
  preferred.
- Tool outputs and deterministic searches must be bounded so large roster/free-agent/trade spaces do not exhaust model context or runtime resources.
- Context size is not the primary exclusion criterion for
  useful approved facts, but the system must measure tokens by block, cache
  reuse, render latency, omitted-record counts, and representative model
  behavior so irrelevant content and accidental duplication can be removed.
- Full-versus-core handbook selection must use the complete
  assembled context and representative attention evaluations, not an
  isolated handbook token threshold.
- Distinguish the provider's native model window from the
  effective active runtime budget. Plan the initial GPT subscription route as
  approximately 272,000 active tokens unless pinned live catalog evidence
  establishes a different value.
- Compaction frequency, latency, failures, pre/post context
  usage, retained-tail size, and queued-message delay must be observable.
- ESPN reads should reuse a short-lived safe cache and
  revalidate an ETag only for the exact normalized request that produced it.
  Eligible reads must also share persistent cache/freshness metadata and a
  short expiring per-key refresh lease or equivalent local coordination
  across ESPN Fantasy MCP, Events, and reference preparation. A network broker
  requires evidence that local coordination is insufficient.
- Current-reference text must be rendered on demand. Event
  monitoring keeps only defined event-critical datasets current; reference
  preparation refreshes only missing or unacceptably stale datasets rather
  than continuously maintaining a rendered file.
- During active NFL game weeks, the compact NFL.com weekly
  injury page is fetched on demand and at a small fixed set of afternoon
  publication-window checks, initially around 4:15 p.m., 5:30 p.m., and
  7:00 p.m. Eastern, and compared by normalized-content hash. The runtime does
  not encode every practice-report calendar permutation merely to reduce this
  small request count. The recorder reads the page every five minutes as well,
  for each week with a game in the next seven days, and keeps each club's
  filing where it changed.
- The current NFL.com inactive publication is initially
  refreshed approximately 95, 85, and 75 minutes before each distinct
  authoritative kickoff. Identical requests are coalesced through shared
  refresh coordination. Exact offsets may be calibrated from fixtures without
  introducing player-aware polling, a manual watchlist, or continuous
  game-day polling.
- ESPN general NFL reads are relevant-team/player scoped and
  locally cached; Core responses honor the observed 15-minute cache horizon,
  and the large league-wide ESPN injury payload is polled by the recorder
  alone, every fifteen minutes while a game kicks off within seven days
  (ADR 0148). The recorder
  reads every game's play list from the Core host as well, with no local
  cache, every five minutes while the game is under way and hourly until seven
  days after its kickoff (ADR 0126).
- Prefer the owner's OpenAI subscription-backed allowance and
  do not enable routine API-key fallback initially. Instrument usage, quota
  pressure, and any overage/API spend; sustained overage requires an explicit
  usage and product-value review.
- Lightweight provider neutrality must not create ongoing
  implementation or evaluation work for an unused provider.
- The initial football-status runtime must not require a paid
  data or social-media API. Paid X post reads and brittle public-page social
  scraping are not accepted substitutes for a stable zero-cost source.

### 6.6 Observability

- All custom services must emit structured logs.
- Logs should correlate service, operation, event, league/scoring period, source fingerprint, Gateway acknowledgement/error, and write result without secrets.
- Operators must be able to inspect OpenClaw/MCP health and each systemd service using documented commands.
- Basic source health, authentication health, data freshness, and write outcomes must be observable. These are also the collector's inputs, so each must be readable from persisted state rather than only from logs. Additional alarms need the argument rather than being added when they seem useful.
- The deployed handbook version, generated-artifact mode,
  handbook tokens/bytes, bounded detail-file reads, and mechanics
  discrepancies must be observable without exposing private memory.
- ESPN transport telemetry must expose safe operation
  category, status/result class, latency, response size, cache/revalidation
  outcome, retry reason, server-directed delay, and cooldown state without
  request credentials or sensitive URLs.
- The deployment must push a periodic liveness signal to an
  external monitoring service that alerts the owner when the signal stops. The
  signal is outbound only; no inbound port, certificate, DNS name, or
  provider-console alert configuration may be introduced to support it. Alerts
  must not route through the AGM Telegram bot, whose failure is one of the
  conditions being detected.
- A local health collector on a systemd timer must compose that
  signal from facts the system produces by operating — systemd unit state and
  restart counts, disk usage, SQLite size, per-dataset last successful fetch and
  freshness, source health, event cursor positions, typed ESPN credential
  health, and journald error patterns. Health must be derived from real work
  rather than from synthetic probes; no scheduled probe may consume the ESPN
  request budget. The suspicion-triggered credential probe
  remains the sole exception and remains suspicion-triggered.
- The health collector and its signal must be invisible to the
  model. No health tool, resource, or skill may enter the deployed agent's
  effective catalog, and no workflow may depend on the agent reporting its own
  health. A failing agent cannot be asked.
- The signal must carry a compact status body giving the owner
  live state — disk, last successful source fetch, credential state, cursor lag,
  last agent turn, and last reconciliation tick — readable from the external
  dashboard without host access. The body reaches a third party, so the redaction discipline governs it.
- Operational alarms must fire on the system failing to work,
  never on the league being quiet, and must not encode a season, calendar, or
  in-season activity expectation. The initial set is disk above threshold,
  degraded credential health, source staleness beyond its dataset's contract, an
  inactive Gateway unit, and an overdue reconciliation tick. Each must name the
  owner action it implies; an alarm with no action is removed rather than tuned.
- Teardown must retire the external check. A dead man's switch
  that outlives its subject alerts indefinitely, which trains the owner to
  dismiss the notifications that matter.
- The deployment must be able to produce the complete
  assembled model context as an inspectable artifact, with component
  boundaries and measured token counts, and the manually triggered deploy must
  emit one. It must reflect what the runtime actually sent rather than what the
  repository intended to assemble; a build-side reconstruction cannot see
  silent bootstrap truncation or a current reference that failed to insert,
  which are the two failures the artifact exists to expose. Producing it must
  not require the model's participation, and the artifact must not enter the
  deployed agent's context or capability surface.
- The deployment must retain a durable record of what the
  assistant did — OpenClaw session transcripts joined to the structured service logs — for at least one full season, so the owner can review
  a period or reconstruct a decision afterward. The record is written by the
  host as a byproduct of operating: no agent tool, skill, or catalog entry may
  exist for it, no workflow may depend on the agent maintaining it, and the
  agent is not informed that it exists. Redaction is best effort at capture
  under the discipline already applied to logs; no retroactive
  scrubbing pass is required, and the record inherits the host protection its
  transcript already carries rather than a stronger one. Retention must be sized
  deliberately against available disk rather than left at a default.

## 7. Explicit non-goals and rejected approaches

The initial system will not:

- build a custom Telegram adapter;
- build a custom LLM reasoning/provider-neutral orchestration loop;
- use Claude Code or Codex Cloud instances as an always-on server;
- depend on ephemeral hosted runners;
- run OpenClaw in Docker;
- expose the initial MCP adapters over Streamable HTTP or another listening
  transport;
- add local MCP OAuth for OpenClaw-owned stdio children;
- allow ordinary tool calls to select arbitrary ESPN leagues;
- automate ESPN login, retain an ESPN password, handle CAPTCHA, or operate a
  server-side browser session;
- build a custom Telegram credential form/operator endpoint or custom iPhone
  browser extension for initial credential recovery;
- use Postgres;
- use Kubernetes, Temporal, or a microservice platform;
- maintain a persistent infrastructure state file, a remote state backend, or
  a long-lived personal deployment branch;
- commit encrypted secrets to the repository or hold installation-specific
  values in version control;
- deploy automatically on push;
- maintain a changelog or cut versioned package releases. `main` is deployed by
  manual workflow, so Git history is the changelog;
- require code-owner assignment or human pull-request review, there being no
  second human. Required status checks on the default branch remain
  worthwhile; required reviews do not;
- add custom backup tooling, encrypted object storage, key custody, or a
  backup retention policy;
- encode a season, offseason, or teardown schedule into the product;
- write anything a commissioner owns rather than a manager: league or draft
  settings, the draft date, a draft reset, or member and scoring administration.
  This one is not "not initially"; it is the boundary of what
  the product is;
- expose raw ESPN HTTP requests or raw transaction-payload construction to the model;
- rotate proxies or browser identities, emulate TLS/device fingerprints,
  solve challenges, or reproduce every browser-generated header to avoid ESPN
  controls;
- deliberately probe ESPN to discover a blocking threshold;
- add paid football-data sources, an automated preseason shadow-comparison
  subsystem, or live Sleeper/nflverse adapters without a new product decision;
- use MCP as the default internal service-to-service protocol;
- convert MCP to HTTP merely so Events or reference preparation can call it;
- continuously poll and rewrite a rendered reference file solely to keep
  ambient context warm;
- use MCP resources/subscriptions for league-event delivery;
- use a synchronous question facility that parks a turn awaiting human input,
  including for approvals and owner setup;
- add a permanent background session lane separate from the conversation;
- add a custom approval classifier or an LLM review layer over typed writes;
- emit mid-turn progress narration for work the typing indicator already
  signals;
- pin messages in the Telegram conversation;
- add a heartbeat, status ping, or still-alive message **to the owner's
  conversation** to compensate for expected silence. Under ADR 0039 the
  out-of-band liveness ping to an external monitor is required rather than
  rejected: it goes to a machine, and only its absence reaches the owner;
- open an inbound port, certificate, or DNS name so an external service can
  probe the host, or configure per-server alerting in the hosting provider's
  console, which would answer only whether the VM is powered on and would need
  recreating by hand after every teardown;
- run a metrics, dashboard, or alerting stack on the monitored host, or add a
  second host to watch the first;
- ping the external monitor from every agent turn, since turns carry no promised
  cadence and a window wide enough to avoid false alarms would prove nothing;
- probe the bot token's update stream from outside to infer that the poller is
  alive, which would fight the live poller and trip its own restart watchdog;
- expose a health, status, or diagnostic capability to the deployed agent;
- add a custom debounce/event-coalescing layer initially;
- add an urgent parallel-agent lane initially;
- add a transactional outbox initially;
- promise lossless or exactly-once event/Telegram delivery;
- generalize into a multi-platform fantasy manager before the personal ESPN use case works;
- split the project across multiple Git repositories initially;
- require a custom approval token, proposal database, deterministic approval state machine, or exhaustive approval-language classifier initially;
- reproduce conversation history declaratively;
- create an independent numerical player projection or adjust ESPN's point
  estimate from football context;
- apply momentum, mean-reversion, or trend reasoning to player output, or
  maintain a running player-value index. Acting on an observed divergence
  between a counterparty's apparent valuation and ESPN's is permitted and is not one of these, because it is a claim about a manager
  rather than about a player;
- ingest historical ESPN projections or projection-versus-actual histories
  into agent context. This bars accumulating a track record in order to model
  where ESPN is systematically wrong, which is competing-forecast construction
  by another name. It does not bar the bounded recent-result surprise block, which compares one period's actual against that period's
  projection, per player, for counterparty purposes, and never aggregates
  across players or periods into a measure of ESPN's accuracy. Nor does it bar
  the recorded history of how and when ESPN changed a player's projections,
  which the agent may read when it asks (ADR 0114). The line is the
  purpose and the aggregation, not the arithmetic;
- add usage, efficiency, NFL matchup, weather, betting, public-market,
  kicker-specific, or D/ST-analysis feeds without a new approved product
  decision;
- expose an unsupported tool or skill and rely on failed calls, approvals, or
  instructions to keep it from being used;
- let the deployed agent discover, install, author, or enable new tools,
  skills, plugins, hooks, or configuration;
- store the replaceable fantasy reference in transcript memory or compaction;
- give the deployed fantasy agent generic web-search or browser access;
- treat scraped ESPN pages as a coherent runtime rulebook;
- add a mechanics MCP lookup service, search index, embeddings, or vector
  store without a new approved design decision supported by concrete failure
  evidence from bounded file reading;
- require a general strategy handbook, strategy search service, embeddings, or
  an instruction to search a strategy library when unsure;
- blend FAB, waiver priority, continuous-waiver timing, and immediate free
  agency into one hybrid acquisition policy, or blend the two waiver order
  models with each other;
- detect or assert collusion. The agent may report that a package sits
  materially outside the range it would construct between two rosters, which is
  a claim about a package. Whether a trade is collusive is a claim about a
  person's intent, made publicly and irreversibly, and the evidence that would
  establish it is precisely what this product does not read;
- enumerate permitted tactics, ship per-tactic conduct rationale, or let the
  agent classify an unenumerated tactic as questionable on its own judgment;
- create an agent-authored reflective decision journal or let the deployed
  agent rewrite portable strategy from realized fantasy outcomes;
- infer live-draft or keeper capabilities from draft-results access. This stands
  unchanged under ADR 0036: draft support is a **pre-draft board written over
  REST and drafted from manually by the owner**, which is a separate write
  capability rather than anything inferred from reading results. An agent
  present in the draft room remains out of scope — it requires a persistent
  socket transport, exclusive ownership of the league seat, and a supervision
  surface the initial architecture does not provide;
- compete on acquisition reaction time against purpose-built automation. The
  advantage sought in the post-clear window is presence during hours when
  human managers are asleep, not speed; that contest is lost by construction
  against a dedicated poller, and its stakes are the players no team valued
  enough to claim;
- trigger waiver-window work from a fixed clock time. Processing begins within
  a window rather than at a published instant and varies between leagues and
  runs, so triggering must follow observed processing state;
- carry approvals, pending actions, or unattended authority in agent-editable
  memory or in transcript text;
- add special matchup-clinching bench logic for a positive-projection player
  in the initial release;
- allow unreviewed research to update authoritative mechanics; or
- allow the deployed agent to modify repository-controlled mechanics,
  strategy, policy, skills, or its default write stance.

## 8. Project-wide acceptance criteria

### 8.1 First useful release

The first useful end-to-end release is accepted when all of the following are demonstrated:

1. From the owner's authorized Telegram chat, normal conversation reaches one main OpenClaw session.
2. OpenClaw lists and calls the ESPN MCP read tools through its configured
   local stdio child.
3. The assistant answers live, fixture-supported questions about league settings, the owner's roster, all rosters, the current matchup, free agents, recent activity, and visible trades for the documented supported league slice.
4. Every outer turn receives one turn-start current fantasy reference outside
   transcript memory. The same immutable snapshot remains in place across
   internal tool/model continuations, and `/audit_lineup` uses the current
   league-applied ESPN projection without independently adjusting it.
   The common strategy in `knowledge/strategy.md` is present, and the lineup
   skill receives its procedure and applicable workflow policy automatically.
5. The reference renderer produces canonical-once output with deterministic
   filtering and source/freshness attribution, starts cleanly without local
   projection history, and retains a marked cached projection when a refresh
   fails.
6. A deterministic minimum slice validates eligibility, locks, and the proposed lineup change before production lineup writes are enabled.
7. For a non-autonomous lineup change, the assistant describes the exact player/slot move and waits for a response it judges to be the owner's explicit approval.
8. The write submits the one action it was invoked for, and its result is
   classified: a refusal, a write ESPN never acknowledged, and one that was
   never sent are reported as three different things. An unacknowledged
   outcome is reconciled by a read rather than resent.
9. A lineup change succeeds live in a test league, and a verification read shows the intended lineup. Invalid/rejected/unknown outcomes are not reported as success.
10. ESPN secrets do not appear in model-visible output, committed fixtures, or normal logs under automated redaction checks.
11. OpenClaw recovers after a normal host reboot and can spawn, discover, and
    invoke both first-slice stdio MCP adapters without separately supervised
    MCP services. The same contract applies to Fantasy Data MCP when its first
    source is released.
12. The manually triggered deploy workflow recreates a functioning fresh
    assistant from provisioning, configuration management, Git, and externally
    held secrets, and
    the teardown workflow destroys it. Provider-native backups are enabled and
    inspectable; a full restore drill may be a later operations gate.
13. The reviewed mechanics handbook exists, its full and core artifacts build
    deterministically from the same modules, and every claim carries an
    explicit evidence state.
14. The measured assembled context selects full-handbook injection or the
    core-plus-bounded-file configuration, and the selected artifact is
    available before reasoning on every supported run.
15. The deployed agent's inspected effective catalog contains only the
    approved semantic tools, bounded knowledge/memory access, minimal runtime
    necessities, and reviewed project skills. Generic web/browser,
    shell/elevated, repository-mutation, self-configuration, extension,
    tool-search, and subagent capabilities are absent rather than merely
    invocation-denied, with the single permitted exception: the
    workspace-scoped `edit` is present, and the gate is that the filesystem
    refuses it on every repository-controlled path.
16. The assistant has been run against a test league, writes included, and
    its handling of hard feasibility, soft-status fallback, missing projections,
    FLEX placement, and stale approval has been observed. Automated tests do not
    invoke an LLM and no exercise catalog is maintained; ADR 0040 governs.
17. The deployed model is OpenAI's recommended agentic GPT through OpenClaw's
    embedded runtime using the standard reasoning effort. Subscription
    authentication survives the required unattended/restart smoke test, and
    the native Codex harness is not selected.
18. The live route's effective context budget is recorded; post-turn
    compaction triggers at the pinned release's reserve, preserves
    the recent verbatim tail, and the complete first-slice workflow finishes
    from a post-compaction baseline without planned compaction.
19. The pre-seeded workspace uses the project `AGENTS.md`/`SOUL.md`, disables
    starter bootstrap, denies all repository-controlled mutations, and allows
    workspace writes only to `USER.md`, `MEMORY.md`, and `APPROVALS.md` with
    dated/session/dreaming memory absent and the heartbeat off. The first
    workflow remains correct when either memory file is empty or unavailable.
20. The deployed ESPN adapter uses the reviewed request
    profile, demonstrates ETag/`304` behavior on a supported read, applies
    bounded retry/cooldown without a request storm, and completes a low-volume
    read smoke test from the actual VPS egress IP.
21. The Telegram surface is deliberately presented: long polling with no
    webhook configuration, a named bot with an avatar and descriptions,
    a written underscore command menu whose entries each name a skill or
    command the owner can run, no acknowledgement reactions in chat, progress narration
    and tool activity confined to a temporary draft that is deleted when the
    answer arrives and absent from the finished transcript,
    link previews disabled, and consistent output formatting at phone width.
    The pinned release is 2026.2.23 or later.

Phase-aware scheduled reconciliation is the next vertical slice, followed by
the event watcher acceleration path. Neither blocks this initial
conversational read/recommend/write proof. The native agent-facing scheduler
is denied, and the scheduling slice uses the context plugin's narrow `jobs`
tool in its place (ADR 0080).

### 8.2 Capability release gates

Each capability is accepted only when:

- its supported league/season behavior is documented, with unsupported cases
  marked rather than assumed to work;
- typed success, failure, and unknown behavior is defined where relevant;
- its deterministic logic has tests, per `docs/testing-strategy.md` §2.1;
- model-facing schemas are bounded and redact sensitive data;
- writes have dry-run coverage, response classification, validation, and an
  enable/disable gate, and have been exercised live in a test league;
- mechanics-dependent workflows use the selected handbook path, preserve
  uncertainty, and do not substitute live web research;
- repository-controlled content is immutable to the deployed runtime; and
- observed research updates the relevant contract in the same change.

A capability that cannot be exercised before the season — waiver processing,
inbound trades, review votes — is accepted on fixtures and reasoning, and its
release record says so rather than implying it was verified against a real
occurrence.

A non-ESPN-Fantasy data capability additionally requires an approved provider,
license/cost decision, canonical identity and authority rules, freshness and
outage behavior, bounded Fantasy Data MCP reads, reference parity, and
event-monitoring behavior only where a defined event consumes it.

### 8.3 Operational acceptance

- Repeated unchanged polls remain quiet.
- Ordinary transient upstream/Gateway failures retry without corrupting checkpoints.
- ESPN cache revalidation, server pacing, retry, and cooldown behavior remains
  bounded; shared refresh coordination prevents avoidable simultaneous
  refreshes, and an ambiguous `403` does not cause a credential-rotation loop.
- Authentication failure is visible without leaking credentials.
- A clean installation with no ESPN state accepts the league ID and credential
  pair through the authorized private Telegram conversation, verifies the
  recognized league/team, and becomes operational without a process restart.
- A simulated invalid credential condition blocks writes, preserves event
  progress, gives generic and iPhone-specific recovery instructions, accepts a
  verified replacement pair without echoing it, and emits one recovery notice.
- Structured logs identify operations and write outcomes without forbidden fields.
- Services expose enough liveness/readiness/status information for the operator to distinguish process health from upstream authentication/data freshness.
- The health collector pings the external check on its timer, and a simulated
  host stop produces an owner alert through both configured channels within the
  configured grace window.
- A simulated failing condition produces an immediate failure ping naming the
  reason, rather than waiting out the grace window.
- The status body carries live state and contains no credential value, fragment,
  private chat content, or sensitive URL.
- The deployed agent's effective catalog contains no health, status, or
  diagnostic capability, and the collector runs without agent involvement.
- Teardown retires the external check, and a subsequent deploy re-registers the
  signal without manual console configuration.
- A global write-disable mechanism can be enabled and verified.
- Handbook version/mode and bounded detail-file access are observable.
- The `USER.md` directive and `MEMORY.md` observation layers are treated as
  mutable installation state rather than Git-managed user configuration, and
  remain copyable through existing operator access without dedicated tooling.
- Teardown destroys the deployment on demand, and a subsequent deploy produces
  a working assistant from Git and externally held secrets alone.

## 9. Progressive scope and assumptions

The product is initially optimized for the documented supported league slice and current season. Detailed handling of keeper/dynasty formats, unusual lineup slots, multiple teams/leagues, specialized transaction rules, and future seasons must be discovered and documented progressively. Unsupported cases must be marked unsupported or experimental rather than inferred.

The following remain assumptions until versioned evidence or tests are attached:

- the pinned OpenClaw release supports the expected main-session, Telegram, skill, cron, MCP, queue-mode, delivery-suppression, acknowledgement, idempotency, auth, and backup behaviors;
- the pinned release supports the required immutable configuration;
- ESPN exposes the required data and writes for the configured league and current season;
- ESPN credentials and transaction endpoints behave as observed during prior
  design research, with no assumed fixed cookie lifetime;
- the selected VPS size is sufficient;
- the configured reasoning model reliably follows the policy and tool-use instructions.

Unresolved decisions are open GitHub issues.
