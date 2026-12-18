# ADR 0026: Add current official game-day inactives and defer social reporting feeds

**Status:** Accepted; amended by ADR 0123 and ADR 0137

**Date:** July 29, 2026

**Related:** [ADR 0006](0006-gateway-event-delivery.md),
[ADR 0011](0011-espn-projection-authority.md),
[ADR 0012](0012-replaceable-current-fantasy-reference.md),
[ADR 0024](0024-three-mcp-shared-source-state.md), and
[ADR 0025](0025-zero-cost-football-status-sources.md)

**Amends:** [ADR 0025](0025-zero-cost-football-status-sources.md)

## Context

ADR 0025 selected ESPN Fantasy as the operational availability source and
NFL.com's weekly injury page as the direct official practice/game-designation
source. Its source experiment found that NFL.com's current inactives page was
server-rendered but did not prove a stable historical inactive contract, so the
initial decision did not select it.

Historical inactive retrieval is not needed for the urgent game-day use case.
Official clubs exchange game-day inactive lists at the NFL's 90-minute
pregame meeting. A current official inactive is a definitive, game-scoped hard
availability fact and can arrive while a fantasy manager still has time to
change an unlocked lineup slot or make a permitted acquisition.

In-game injury announcements and reports from national or team beat reporters
can arrive earlier than ESPN or a later official report. They are much less
often actionable once the affected player's game has locked, and unofficial
reports remain uncertain. The official X API is paid per returned post; broad
beat-reporter monitoring would introduce another credential, cost, noisy
content, source-list maintenance, and uncertain filtering. Public-page
scraping would add fragility and policy risk. No stable, complete, zero-cost
social delivery source was demonstrated.

The current reference already includes all fantasy rosters, a broad
fantasy-relevant available-player pool, typed availability, and explicitly
sourced active/inactive state. A separate watchlist, workflow-registration
mechanism, model-output inspection, or model-managed subscription set is not
needed.

## Decision

Add NFL.com's **current** game-day inactive publication as an approved
zero-cost `fantasy-data` source. Do not claim a historical inactive archive.

The shared `fantasy-data` application layer will:

- fetch and parse the complete current inactive publication, including
  offensive, defensive, and special-teams players;
- retain provider-native rows even when a player is outside the ESPN fantasy
  player universe;
- join a row to a canonical ESPN player only with sufficient identity evidence;
- scope every inactive fact to its season, week, and NFL game;
- retain only the last successfully parsed source snapshot needed for current
  state and change detection; and
- expose the same normalized facts to Fantasy Events, current-reference
  preparation, and Fantasy Data MCP without making internal callers use MCP.

Fantasy Events will schedule a small bounded set of refreshes relative to each
distinct authoritative kickoff time already required for lock handling. The
initial target is approximately 95, 85, and 75 minutes before kickoff. Shared
per-key refresh coordination coalesces identical page requests. Exact offsets
remain fixture- and season-calibrated operational values, not a reason to add
player-aware scheduling, a manual watchlist, or a hard-coded weekday/game-wave
calendar.

For the weekly NFL.com injury page, use a simple bounded publication window
during active NFL game weeks rather than encode every NFL practice-report
calendar rule. Initial operational targets are approximately 4:15 p.m.,
5:30 p.m., and 7:00 p.m. Eastern each day, plus explicit on-demand refresh.
Normalized content hashes suppress unchanged work. These are conservative
starting values to calibrate, not provider-guaranteed publication deadlines.

Inactive snapshot comparison is game-scoped:

- the first complete snapshot for a game or publication wave may emit an
  `official_inactives_published` event containing the current applicable rows;
- later complete snapshots emit exact added, removed, or corrected rows when
  source completeness makes that inference safe;
- loss of a prior snapshot may fall back to a bounded
  `official_inactives_updated` event with `change_details_unavailable`;
- an empty, partial, stale, rolled-over, or malformed page must not imply that
  previously inactive players became active; and
- a prior game's inactive fact remains historically applicable only to that
  game and is omitted from current availability after its scope ends.

Events remain thin but specific. When a reliable diff exists, the envelope
names the affected game and players and instructs the agent to reload
authoritative state. It does not contain replacement analysis. The ambient
reference automatically renders a compact, game/team-grouped official inactive
block alongside other non-normal availability; it does not require a model
request or workflow-specific registration. Full rows remain retrievable through
Fantasy Data MCP.

Availability authority remains typed, not one global last-write-wins ranking:

1. a directly sourced official inactive is definitive for participation in its
   applicable game and is a hard exclusion;
2. other applicable official hard ineligibility such as `out`, suspension,
   reserve-list status, or release independently controls usability;
3. `questionable` and `doubtful` are forecasts rather than hard exclusions;
4. ESPN Fantasy remains authoritative for ESPN-specific eligibility, roster,
   lock, transaction, and IR-slot behavior; and
5. attributed reporter expectations or practice observations are advisory and
   cannot override an applicable official fact.

An explicit official `active` fact means eligible for that game, not healthy,
unlimited, or guaranteed usage. Absence from an incomplete or unverified
inactive page is not converted to active. A positive ESPN projection for an
officially inactive player is a deterministic hard conflict; the inactive
status wins for feasibility.

Defensive inactives are retained and may be shown for D/ST awareness, but they
do not authorize a homemade numerical adjustment. After official inactives are
published, refresh the relevant ESPN Fantasy state so any provider projection
change is visible. ADR 0011 continues to prohibit changing ESPN projections
from injuries, matchup news, reporter judgment, or model-estimated player
importance.

Do not add an X/Twitter, team-beat, national-reporter, or generic social feed to
the initial runtime. Preserve the architectural distinction between official
facts and provisional attributed claims so a later approved source can be
added without collapsing the two. Raw reporter feeds must never become ambient
reference content. A future bounded feed would begin with a small number of
league-wide reporters, use allowlisted sources and deterministic candidate
filtering, retain attribution and claim state, and require explicit source,
cost, security, and action-authority review.

## Consequences

- Direct official game-day inactives close the most consequential availability
  gap without adding a paid source, new process, MCP server, or deployment
  credential.
- The existing three-MCP and shared-library architecture is unchanged.
- The source fetch is league-wide and simple; model-visible presentation is
  compact and game-scoped rather than controlled by a second relevance system.
- The event checkpoint needs one last-good normalized inactive snapshot, but no
  historical inactive database is required.
- Identity ambiguity, incomplete publication coverage, page rollover, kickoff
  rescheduling, corrections, and HTML drift must fail unknown rather than
  produce false active/inactive facts.
- The current inactive parser and publication timing need live-season
  revalidation. Failure degrades to ESPN operational status and a clear source
  health warning.
- In-game injury awareness remains best-effort through selected ESPN/NFL
  surfaces. A dedicated live source is future work because its immediate
  fantasy value is limited after lock.
- Social reporting remains speculative until a complete-enough, stable,
  zero-cost and policy-compatible delivery source exists.

## Alternatives rejected

- Poll only games containing rostered or currently questionable players.
- Maintain a manual player watchlist or infer interest from model output and
  short-lived workflows.
- Poll the inactive page continuously throughout game day.
- Treat disappearance from the page as proof that a player became active.
- Omit all defensive players before knowing whether D/ST analysis needs them.
- Apply model-invented or hand-tuned D/ST projection adjustments for defensive
  inactives.
- Pay for the X API or scrape X public pages for the initial personal project.
- Feed raw social posts into the persistent reference or allow provisional
  reports to override official facts.
