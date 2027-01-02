# Architecture Decision Records

ADRs preserve significant decisions and the rationale available when they were made. They do not record ordinary implementation details such as exact filenames, table names, helper libraries, or formatting tools.

A record ships in the pull request that carries the decision. State what was decided and why, and name rejected alternatives only where something real was rejected rather than to fill a heading. Records 0001 to 0010 run about thirty lines and are good records: length is not a measure of rigour. A record is not edited after the fact except to add a supersession pointer, which is what makes the collection trustworthy.

Statuses:

- **Proposed:** under consideration or dependent on unresolved evidence.
- **Accepted:** authoritative unless superseded.
- **Superseded:** replaced by a later ADR.

A record that supersedes or amends an earlier one names it in its own status line, and the earlier record gains the pointer back, in its status line or an `**Amended by:**` line: a reader who arrives at the older record has no other way to learn that a later one changed it. That pointer is the whole obligation. Which sections a decision rewrote is not recorded; the record itself is the current statement. Add the row to the table below at the same time.

| ADR | Decision | Status |
|---|---|---|
| [0001](0001-openclaw-agent-host.md) | OpenClaw as the agent host and one-assistant runtime | Accepted |
| [0002](0002-monorepo.md) | One monorepo with independently packageable components | Accepted |
| [0003](0003-native-nixos-vps.md) | Native NixOS VPS provisioned with OpenTofu | Superseded by ADR 0030 |
| [0004](0004-custom-semantic-espn-integration.md) | Custom semantic ESPN integration hiding undocumented wire details | Accepted; amended by ADR 0044 and ADR 0120 |
| [0005](0005-agent-facing-mcp-boundaries.md) | Separate agent-facing MCP services; shared libraries internally | Superseded by ADR 0021 |
| [0006](0006-gateway-event-delivery.md) | Direct best-effort Gateway event delivery with simple checkpoints | Accepted; amended by ADR 0076 and ADR 0132 |
| [0007](0007-storage-model.md) | Git/OpenClaw/SQLite storage split; no Postgres | Superseded by ADR 0014 |
| [0008](0008-conversational-approval-and-autonomy.md) | Conversational approval plus a committed autonomous-write allowlist | Accepted |
| [0009](0009-openclaw-scheduling.md) | OpenClaw cron for assistant work; long-running service for monitoring | Superseded by ADR 0016 |
| [0010](0010-configurable-flagship-model.md) | Configurable flagship model through OpenClaw | Superseded by ADR 0017 |
| [0011](0011-espn-projection-authority.md) | ESPN league-applied pregame projection as the sole numerical player forecast | Superseded by ADR 0192; amended by ADR 0097, ADR 0106, ADR 0113, ADR 0114, ADR 0125, ADR 0135, ADR 0151, ADR 0154, and ADR 0169 |
| [0012](0012-replaceable-current-fantasy-reference.md) | Replaceable lower-trust current fantasy reference on every outer turn | Accepted; amended by ADR 0075, ADR 0110, ADR 0114, ADR 0139, and ADR 0158 |
| [0013](0013-curated-mechanics-context.md) | Curated modular mechanics handbook with full-first context inclusion and bounded file fallback | Accepted |
| [0014](0014-portable-baseline-and-installation-state.md) | Portable repository baseline separated from mutable owner/league installation state | Accepted |
| [0015](0015-disable-deployed-agent-web-access.md) | No generic web-search or browser capability for the deployed fantasy agent | Accepted |
| [0016](0016-runtime-derived-phase-aware-scheduling.md) | Runtime-derived phase-aware OpenClaw scheduling with a non-exhaustive purpose catalog | Accepted |
| [0017](0017-openai-gpt-openclaw-embedded-runtime.md) | OpenAI flagship GPT through the embedded OpenClaw runtime | Accepted; amended by ADR 0105 |
| [0018](0018-early-boundary-compaction.md) | Completed-turn compaction with generous next-task headroom | Accepted |
| [0019](0019-purpose-built-openclaw-workspace-and-curated-memory.md) | Purpose-built immutable OpenClaw workspace with one curated open-memory file | Accepted |
| [0020](0020-minimize-model-visible-capability-surface.md) | Minimal positive-allowlisted model-visible tools, skills, and plugins | Accepted; amended by ADR 0049, ADR 0059, ADR 0064, and ADR 0120 |
| [0021](0021-single-league-stdio-mcp.md) | Two single-league stdio MCP adapters over shared semantic libraries | Superseded by ADR 0024 |
| [0022](0022-telegram-espn-credential-rotation.md) | Owner-only Telegram ESPN setup and credential rotation | Accepted |
| [0023](0023-conservative-browser-compatible-espn-client.md) | Conservative browser-compatible ESPN HTTP client | Accepted; amended by ADR 0093, ADR 0104, and ADR 0109 |
| [0024](0024-three-mcp-shared-source-state.md) | Three agent-facing stdio MCP domains over shared source state | Accepted |
| [0025](0025-zero-cost-football-status-sources.md) | ESPN Fantasy plus NFL.com weekly reports and optional ESPN NFL enrichment | Accepted; amended by ADR 0123, ADR 0125, ADR 0126, and ADR 0148 |
| [0026](0026-official-game-day-inactives.md) | Current official game-day inactives; social reporting feeds deferred | Accepted; amended by ADR 0123 and ADR 0137 |
| [0027](0027-two-layer-agent-editable-memory.md) | Two-layer agent-editable memory split by directive versus observation | Accepted |
| [0028](0028-owner-setup-skill.md) | One resumable owner-setup skill covering connection and a minimal knowledge pass | Accepted |
| [0029](0029-declared-reconciliation-tick.md) | One declared reconciliation tick owns schedule correctness | Accepted |
| [0030](0030-hetzner-vps-stateless-ansible-provisioning.md) | Hetzner VPS provisioned with stateless Ansible | Accepted |
| [0031](0031-manual-github-actions-deployment.md) | Manual GitHub Actions deployment with externally-held secrets | Accepted |
| [0032](0032-telegram-delivery-and-turn-discipline.md) | Suppressed-by-default delivery, explicit notification, and short turns | Accepted; amended by ADR 0076 |
| [0033](0033-multi-game-availability-conversion.md) | Published flat availability factor converts ESPN multi-game projections to expected points | Accepted; amended by ADR 0154 |
| [0034](0034-pre-approved-unattended-plans.md) | Expiring purpose-built artifacts carry pre-approved authority for unattended overnight work | Superseded by ADR 0101 |
| [0035](0035-measured-availability-factors.md) | Availability factor derived by measurement over public game logs rather than inherited from the publisher | Accepted; amended by ADR 0154 |
| [0036](0036-pre-draft-board-drafted-manually.md) | Draft support is a pre-draft board on a VORP baseline; the owner drafts manually; live-draft agency deferred | Accepted |
| [0037](0037-draft-day-schedule-and-post-draft-record.md) | Draft jobs derived live from a mutable schedule; tier sheet accepted; post-draft record with lineup-scored roster ranking and no grade | Accepted; amended by ADR 0100 |
| [0038](0038-tiered-conduct-classification.md) | Tiered conduct classification with default permit and an unenumerated tier 1 | Accepted; amended by ADR 0130 |
| [0039](0039-external-liveness-monitoring.md) | External dead-man's-switch liveness monitoring with an agent-unaware host collector | Accepted |
| [0040](0040-verification-scoped-to-silent-failures.md) | Verification scoped to failures that are silent and expensive | Accepted |
| [0041](0041-python-dependencies-in-the-nix-closure.md) | Python dependencies enter the Nix closure from the lockfile rather than being installed at deploy | Superseded by ADR 0053 |
| [0042](0042-portable-openclaw-configuration.md) | One portable OpenClaw configuration consumed by NixOS and by an unsupported local run | Accepted |
| [0043](0043-dependency-direction-reviewed-not-enforced.md) | Dependency direction is reviewed rather than enforced | Accepted |
| [0044](0044-hand-written-fixtures.md) | Fixtures are written by hand from a capture that stays local | Accepted |
| [0045](0045-write-path-validation-ownership.md) | Write-path validation is input schema and upstream classification, with legality carried by candidate generation | Accepted; extended by ADR 0048; amended by ADR 0120 |
| [0046](0046-eu-location-and-current-generation-tier.md) | Host runs in the EU on a current-generation shared tier | Accepted |
| [0047](0047-native-scheduler-and-heartbeat-tick.md) | Native scheduler used directly, with the heartbeat as the declared tick | Superseded by ADR 0080 |
| [0048](0048-agent-owns-runtime-write-judgment.md) | Runtime write judgment belongs to the agent, not the write path | Accepted |
| [0049](0049-workspace-scoped-edit-for-memory.md) | Agent memory files written with workspace-scoped `read` and `edit` | Accepted |
| [0050](0050-session-and-journal-retention.md) | Session and journal retention pinned as one disk budget | Accepted |
| [0051](0051-draft-board-write-is-autonomous.md) | The draft board write is the first autonomous-write allowlist entry | Superseded by ADR 0128 |
| [0052](0052-local-execution-is-documented.md) | Local execution is a documented way to run the installation | Accepted |
| [0053](0053-remove-nix.md) | Nix removed: toolchain from the workspace lockfile and pinned hooks, OpenClaw from npm, host configured with Ansible | Accepted |
| [0054](0054-hand-written-telegram-command-menu.md) | The Telegram command menu is written by hand rather than registered natively | Accepted |
| [0055](0055-post-turn-compaction-mode.md) | Compaction runs at the post-turn threshold, in the lighter mode that carries one | Superseded by ADR 0077 |
| [0056](0056-notification-threshold-and-rate.md) | A changed action is the notification threshold, and a transition is the rate limit | Accepted; amended by ADR 0076 and ADR 0129 |
| [0057](0057-owner-telegram-id-held-as-a-secret.md) | The owner's Telegram id is held as a deployment secret rather than a variable | Accepted |
| [0058](0058-one-player-one-team-correlation.md) | A move is one player and one team, matched inside a window | Superseded by ADR 0076 |
| [0059](0059-wake-procedure-in-a-skill.md) | The wake's procedure is a skill, and the wake file leaves ordinary turns | Accepted |
| [0060](0060-frozen-specifications.md) | The specifications are frozen and the queue carries the obligations they held | Superseded by ADR 0073 |
| [0061](0061-liveness-check-registered-by-the-deploy.md) | The liveness check is registered by the deploy, matched by the installation's name | Accepted |
| [0062](0062-fantasy-data-tool-surface.md) | The Fantasy Data surface is domain-named, scope-bound, and admitted one consumer at a time | Accepted; amended by ADR 0096, ADR 0120 and ADR 0123 |
| [0063](0063-composed-tools-read-their-own-sources.md) | Composed manager tools read their own sources; the platform adapter keeps reads and writes | Accepted; amended by ADR 0091, ADR 0120, and ADR 0136 |
| [0064](0064-repository-shipped-context-plugin.md) | A repository-shipped plugin carries what has to be in every prompt | Accepted |
| [0065](0065-mechanics-core-in-context-modules-on-demand.md) | The mechanics core is in every prompt and the modules are read on demand | Accepted; amended by ADR 0085 and ADR 0098 |
| [0066](0066-messaging-reach-is-the-transports-not-the-schemas.md) | The messaging tool's reach is the transport's, and the addressing parameters advertise a capability the bot does not have | Accepted |
| [0067](0067-no-bundled-hooks.md) | No bundled hook runs, and the switch that says so is the global one | Accepted |
| [0068](0068-strategy-in-every-prompt.md) | The common strategy is in every prompt, and the contract keeps the state-refresh rule | Accepted; amended by ADR 0095 |
| [0069](0069-no-trade-review-mode-and-no-hidden-veto-tool.md) | ESPN has no trade-review mode, and the veto tool is not hidden when one is not configured | Accepted |
| [0070](0070-no-hard-conflict-alert.md) | The hard-conflict alert is not built, because ESPN suppresses almost every conflict itself | Accepted |
| [0071](0071-the-release-owns-the-model-credential.md) | The release owns the model credential, seeded once by the deploy | Accepted |
| [0072](0072-openclaw-2026-9-3-pin.md) | The pinned release moves to 2026.9.3, and its moved defaults are taken rather than worked around | Accepted |
| [0073](0073-living-documents-without-identifiers.md) | The documents are living again, and the identifier system is retired | Accepted; amended by ADR 0095 |
| [0074](0074-opinion-and-ownership-as-counterparty-evidence.md) | Analyst opinion and ESPN's ownership figures are admitted as evidence about managers, never about players | Accepted |
| [0075](0075-whole-league-reference-in-labelled-facts.md) | The current fantasy reference covers the whole league, written as labelled facts | Accepted; amended by ADR 0110 |
| [0076](0076-what-wakes-the-agent.md) | What wakes the agent, from which source, and in what words | Accepted; amended by ADR 0089, ADR 0090, ADR 0103, and ADR 0132 |
| [0077](0077-compact-after-delivery.md) | Compaction runs after the reply is delivered, in safeguard mode | Accepted |
| [0078](0078-one-session-final-reply-only.md) | Every input reaches one session, and the final reply is the only voice | Accepted |
| [0079](0079-projection-change-log-for-the-owner.md) | A projection change log kept for the owner, out of the agent's reach | Superseded by ADR 0081 |
| [0080](0080-jobs-and-wake-as-injections.md) | The agent's jobs and the wake arrive as injections, and the heartbeat is off | Accepted |
| [0081](0081-projection-recorder-off-the-host.md) | The projection recorder runs off the host, from ESPN's league template | Superseded by ADR 0114 |
| [0082](0082-jobs-timed-from-published-instants.md) | Every job is timed from an instant ESPN publishes, plus a fixed offset | Accepted; amended by ADR 0094, ADR 0107, and ADR 0112 |
| [0083](0083-every-installation-is-its-own.md) | The repository develops the agent, and every installation is its own | Accepted |
| [0084](0084-tests-of-text-not-of-code.md) | Tests of code need no argument; checks over text do | Accepted |
| [0085](0085-old-tool-results-pruned.md) | Old tool results are pruned from the prompt | Accepted |
| [0086](0086-reads-shaped-by-use.md) | Player and league-activity reads are shaped by how the agent uses them | Accepted |
| [0087](0087-compaction-model-and-kept-history.md) | A faster model writes the compaction summary, and more recent history is kept | Accepted; amended by ADR 0105 |
| [0088](0088-surprise-ranked-by-usual-miss.md) | Recent-result surprises are ranked by the miss usual for the position and projection | Accepted |
| [0089](0089-waiver-run-reviewed-not-woken.md) | A waiver run is reviewed by its scheduled check, not woken for | Accepted |
| [0090](0090-veto-votes-from-the-pending-tally.md) | A veto vote short of the threshold is read from the pending tally | Superseded by ADR 0132 |
| [0091](0091-projections-say-whether-their-game-is-in.md) | Projections say whether their player's last game is in them | Accepted; amended by ADR 0119 |
| [0092](0092-wake-liveness-from-the-scheduler.md) | The wake's liveness is read from the scheduler's own record | Accepted |
| [0093](0093-final-whistle-projection-snapshots.md) | The events service snapshots projections at each final whistle | Superseded by ADR 0119 |
| [0094](0094-offers-withdrawn-for-a-reason.md) | A trade offer is withdrawn where there is a reason to, not at a fixed point | Accepted; amended by ADR 0145 |
| [0095](0095-strategy-has-one-source.md) | The strategy the agent reads is the only source of it | Accepted |
| [0096](0096-depth-on-demand-and-moves-with-the-headlines.md) | Listed depth is read on demand, and NFL moves ride with the headlines | Accepted; amends ADR 0062; amended by ADR 0120 |
| [0097](0097-estimated-pending-projection-updates.md) | ESPN's pending projection update may be estimated at its measured rate | Accepted; amended by ADR 0106 and ADR 0119 |
| [0098](0098-agent-reads-rules-not-evidence.md) | The agent reads the handbook's rules, not how they were established | Accepted |
| [0099](0099-value-against-the-weekly-starter-line.md) | Players are valued week by week against the league's starter line, over the league's own weeks | Accepted; amended by ADR 0124 |
| [0100](0100-roster-ranking-by-week-and-a-board-only-the-draft-saw.md) | Rosters are ranked by their best lineup in each remaining league week; the draft's board is refused once a game has kicked off since the draft | Accepted |
| [0101](0101-owner-granted-approvals.md) | The owner grants deferred and standing authority in a record every turn sees, over a committed default stance | Accepted; amended by ADR 0108 and ADR 0128 |
| [0102](0102-espn-cookies-outside-the-transcript.md) | The owner's ESPN cookies are installed before their message's turn and masked before any transcript write | Accepted |
| [0103](0103-inactives-wake-nothing.md) | Game-day inactives wake nothing; the weekly report does | Accepted |
| [0104](0104-polling-interval-paces-a-repeated-request.md) | ESPN's polling interval paces a repeated request, not the next page | Accepted |
| [0105](0105-gpt-6-models.md) | The agent runs on GPT-6.1 Sol, and GPT-6 Luna writes the compaction summary | Accepted; amended by ADR 0134 |
| [0106](0106-estimates-of-espns-coming-figure.md) | Where ESPN's projection will land may be estimated for a change of role and for a branch ESPN has not priced; a competing forecast of the player stays prohibited | Accepted; amended by ADR 0115, ADR 0119, and ADR 0192 |
| [0107](0107-weekly-roster-pass.md) | The weekly roster pass composes skills that also run alone, and its only state is the claims pending at ESPN | Accepted; amended by ADR 0124 |
| [0108](0108-reordering-approved-claims.md) | Reordering waiver claims the owner already approved needs no further approval | Superseded by ADR 0128 |
| [0109](0109-the-http-librarys-own-user-agent.md) | Every ESPN and NFL.com read sends the HTTP library's own `User-Agent` | Accepted; amends ADR 0023 and ADR 0093 |
| [0110](0110-reference-at-the-end-of-the-system-prompt.md) | The current fantasy reference sits at the end of the system prompt | Accepted; amends ADR 0012 and ADR 0075 |
| [0111](0111-lineup-for-this-weeks-win-chance.md) | This week's lineup is also chosen for the chance of winning the matchup | Accepted; amended by ADR 0124 and ADR 0195 |
| [0112](0112-trade-jobs-bounded-by-the-deadline.md) | The trade deadline bounds the trade search and gets a search of its own | Accepted; amends ADR 0082 |
| [0113](0113-a-projection-espn-does-not-publish-is-zero.md) | A projection ESPN does not publish is zero | Accepted; amends ADR 0011; amended by ADR 0122 and ADR 0154 |
| [0114](0114-projection-recorder-in-every-installation.md) | The recorder runs in every installation, and the agent may read its history | Accepted; supersedes ADR 0081 and amends ADR 0011 and ADR 0012; amended by ADR 0117, ADR 0123, ADR 0125, ADR 0126, ADR 0127, ADR 0132, ADR 0137, ADR 0140, ADR 0142, ADR 0148, ADR 0151, ADR 0155, and ADR 0165 |
| [0115](0115-backup-estimate-on-espns-arithmetic.md) | A ruled-out starter's replacement is estimated on ESPN's projection arithmetic | Accepted; amends ADR 0106; extended by ADR 0144 |
| [0116](0116-tool-descriptions-within-the-runtimes-limit.md) | A tool's description fits what the runtime passes to the model | Accepted |
| [0117](0117-recorder-reads-espns-season-simulation.md) | The recorder reads ESPN's season simulation, and the agent may read what it kept | Accepted; amends ADR 0114; amended by ADR 0123 |
| [0118](0118-plugin-failures-page-on-a-run.md) | A context plugin failure pages on a run of three, from the plugin's own record | Accepted; amends ADR 0039 |
| [0119](0119-post-game-estimate-from-the-steps-still-to-come.md) | The post-game estimate runs the update steps the history shows still to come | Accepted; supersedes ADR 0093 and amends ADR 0091, ADR 0097 and ADR 0106; amended by ADR 0121 and ADR 0143 |
| [0120](0120-the-agent-and-its-suite.md) | The agent is a power user, and the system is its suite | Accepted; amends ADR 0004, ADR 0020, ADR 0045, ADR 0062, ADR 0063, and ADR 0096 |
| [0121](0121-kickers-get-the-post-game-estimate.md) | Kickers get the post-game estimate | Accepted; amends ADR 0119. Amended by ADR 0143 |
| [0122](0122-a-pulled-week-shows-espns-earlier-figure.md) | A week ESPN pulled shows what ESPN projected before | Accepted; amends ADR 0113; amended by ADR 0154 |
| [0123](0123-the-recorder-keeps-the-weekly-injury-report.md) | The recorder keeps NFL.com's weekly injury report | Accepted; amends ADR 0025, ADR 0026, ADR 0062, ADR 0114 and ADR 0117 |
| [0124](0124-the-season-model-judges-a-decision.md) | A decision is judged by the change it makes to the season model's title odds, beside a simple method, and the agent explains it | Accepted; amends ADR 0099, ADR 0107, and ADR 0111 |
| [0125](0125-the-recorder-keeps-weather-forecasts.md) | The recorder keeps weather forecasts for open-air games, from Open-Meteo | Accepted; amends ADR 0011, ADR 0025 and ADR 0114 |
| [0126](0126-the-recorder-keeps-espns-play-by-play.md) | The recorder keeps ESPN's play-by-play | Accepted; amends ADR 0025 and ADR 0114; amended by ADR 0165 |
| [0127](0127-the-recorder-keeps-the-bound-leagues-state.md) | The recorder keeps the bound league's state | Accepted; amends ADR 0114; amended by ADR 0132, ADR 0139, ADR 0149, ADR 0150, and ADR 0151 |
| [0128](0128-every-write-asks-but-a-reversible-lineup-at-a-deadline.md) | Every write asks the owner, except a reversible lineup change at a deadline | Accepted; supersedes ADR 0051 and ADR 0108; amends ADR 0101; amended by ADR 0145 |
| [0129](0129-an-unprompted-message-needs-a-point-of-the-agents-own.md) | An unprompted message needs a point of the agent's own | Accepted; amends ADR 0056 |
| [0130](0130-only-losing-on-purpose-needs-confirmation.md) | Only losing on purpose needs confirmation, and elimination leaves a result to play for | Accepted; amends ADR 0038 |
| [0131](0131-the-read-cache-keeps-no-record.md) | The read cache keeps no record of what it returned | Accepted |
| [0132](0132-events-are-read-from-the-recorders-history.md) | Events are read from the recorder's history | Accepted; amends ADR 0006, ADR 0076, ADR 0114, and ADR 0127; amended by ADR 0150; supersedes ADR 0090 |
| [0133](0133-follow-extended-stable-openclaw.md) | The pin follows OpenClaw's extended-stable release and moves to 2026.11.33, every deploy runs the release's state repair, and injections follow a running turn to keep their silence | Accepted; amends ADR 0053, ADR 0071, ADR 0072, ADR 0077, ADR 0078, and ADR 0080; amended by ADR 0141 and ADR 0162 |
| [0134](0134-gpt-6-3-astra.md) | The agent runs on GPT-6.3 Astra | Accepted; amends ADR 0105 |
| [0135](0135-the-season-model-scores-espns-stat-lines.md) | The season model scores ESPN's projected stat lines by the league's rules, read in one template read | Accepted; amends ADR 0011 |
| [0136](0136-fantasy-tools-reads-the-recorded-injury-report.md) | Fantasy Tools reads the recorded injury report through Fantasy Data | Accepted; amends ADR 0063 |
| [0137](0137-the-recorder-keeps-the-game-day-inactive-lists.md) | The recorder keeps the game-day inactive lists | Accepted; amends ADR 0026 and ADR 0114 |
| [0138](0138-the-season-model-s-runs-are-kept.md) | What the season model said is kept, under a version taken from its code | Accepted; amended by ADR 0158, ADR 0161, and ADR 0177 |
| [0139](0139-the-reference-is-read-from-the-recorders-history.md) | The reference is read from the recorder's history | Accepted; amends ADR 0012 and ADR 0127; amended by ADR 0142, ADR 0149, ADR 0150, ADR 0151, and ADR 0155 |
| [0140](0140-the-recorder-keeps-the-nfl-schedule.md) | The recorder keeps the NFL schedule | Accepted; amends ADR 0114 |
| [0141](0141-a-deploy-stops-the-gateway-only-when-it-must.md) | A deploy stops the gateway, and the liveness timer with it, only for a repair the state still needs | Accepted; amends ADR 0133 |
| [0142](0142-a-write-is-read-back-into-the-history.md) | A write the agent makes is read back into the history as it lands | Accepted; amends ADR 0114 and ADR 0139 |
| [0143](0143-estimates-while-a-future-opponent-plays.md) | Keep a finished team's estimate while a future opponent plays | Accepted. Amends ADR 0119 and ADR 0121 |
| [0144](0144-promotion-estimates-by-week.md) | Estimate a promotion for each requested week | Accepted. Extends ADR 0115. Extended by ADR 0147 |
| [0145](0145-an-offer-lapses-at-its-cutoff.md) | An offer that should stop being acceptable is sent with that point as its expiry | Accepted. Amends ADR 0094 and ADR 0128 |
| [0146](0146-no-memory-plugin.md) | No memory plugin loads, so the agent's memory files always reach the prompt | Accepted; amends ADR 0019 |
| [0147](0147-teammate-absences.md) | Estimate individual changes across an offense when teammates sit | Accepted. Extends ADR 0144 |
| [0148](0148-the-recorder-keeps-espns-injury-listings.md) | The recorder keeps ESPN's injury listings | Accepted; amends ADR 0025 and ADR 0114 |
| [0149](0149-the-recorder-keeps-the-activity-feed.md) | The recorder keeps the league's activity feed | Accepted; amends ADR 0127 and ADR 0139; amended by ADR 0150 |
| [0150](0150-the-history-keeps-login-ids.md) | The history keeps members' login ids | Accepted; amends ADR 0127, ADR 0132, ADR 0139, and ADR 0149 |
| [0151](0151-the-reference-scores-kept-stat-lines.md) | The reference scores the stat lines the recorder kept | Accepted; amends ADR 0011, ADR 0114, ADR 0127, and ADR 0139 |
| [0152](0152-dashboard-owner.md) | Telegram authenticates the dashboard owner | Accepted. Amended by ADR 0166 |
| [0153](0153-dashboard-https.md) | Public HTTPS for the dashboard on the host address | Accepted |
| [0154](0154-each-week-counts-for-the-chance-he-plays-it.md) | Each week counts for this system's chance the player plays it | Accepted; amends ADR 0011, ADR 0033, ADR 0035, ADR 0113, and ADR 0122; amended by ADR 0192 and ADR 0194 |
| [0155](0155-the-reference-shows-the-news-the-recorder-kept.md) | The reference shows the NFL news the recorder kept | Accepted; amends ADR 0114 and ADR 0139; amended by ADR 0156 |
| [0156](0156-the-reference-shows-espns-win-chance-alone.md) | The reference shows ESPN's win chance alone, and asks no source for anything | Accepted; amends ADR 0155; amended by ADR 0169 |
| [0157](0157-a-past-run-is-played-from-the-record.md) | A run on a past league is played from the record alone | Accepted |
| [0158](0158-the-reference-is-rendered-ahead-of-the-turn.md) | The reference is rendered ahead of the turn | Accepted; amends ADR 0012 and ADR 0138; amended by ADR 0161 |
| [0159](0159-season-comparisons-share-nfl-games.md) | Season comparisons share NFL games | Accepted; amended by ADR 0164 and ADR 0167 |
| [0160](0160-replay-fantasy-leagues.md) | Replay fantasy leagues on independent NFL draws | Accepted. Extends ADR 0159 |
| [0161](0161-resumable-season-odds.md) | The reference and manual season runs share resumable work | Accepted. Amends ADR 0138 and ADR 0158. Amended by ADR 0163 and ADR 0173 |
| [0162](0162-pin-openclaw-2026-12-8.md) | OpenClaw is pinned to 2026.12.8 exactly, its compaction threshold is taken, and the check on that threshold is removed | Accepted; amends ADR 0133 |
| [0163](0163-the-live-week-shares-the-queue.md) | The live week shares the season's queue, under one order | Accepted. Amends ADR 0161. Amended by ADR 0173 and ADR 0175 |
| [0164](0164-ship-the-fitted-nfl-game-model.md) | A release ships the NFL game model already fitted | Accepted; amends ADR 0159; amended by ADR 0167 |
| [0165](0165-the-recorder-follows-live-games.md) | The recorder follows live games as ESPN pushes them | Accepted; amends ADR 0114 and ADR 0126; amended by ADR 0171 and ADR 0182 |
| [0166](0166-the-open-matchup-page-polls.md) | An open matchup page keeps asking, for up to a day | Accepted; amends ADR 0152; amended by ADR 0179 |
| [0167](0167-live-matchups-draw-play-by-play.md) | Live matchups draw from the play-by-play game model | Accepted; amends ADR 0159 and ADR 0164 |
| [0168](0168-a-live-game-goes-on-from-the-first-sign-of-a-score.md) | A live game goes on from the first sign of a score | Accepted; amended by ADR 0196 |
| [0169](0169-the-matchup-page-shows-our-own-odds.md) | The matchup page shows the season model's odds on simulated games | Accepted; amends ADR 0011 and ADR 0156; amended by ADR 0170, ADR 0172, ADR 0180, ADR 0195, ADR 0198, and ADR 0200 |
| [0170](0170-one-nfl-game-costs-only-its-own-matchups.md) | An NFL game that cannot be simulated costs only its own matchups their odds | Accepted; amends ADR 0169; amended by ADR 0176 |
| [0171](0171-the-live-feed-is-put-right-without-leaving-it.md) | The live feed is put right without leaving the connection | Accepted; amends ADR 0165 |
| [0172](0172-a-play-is-set-beside-every-run-of-the-other-games.md) | A play is set beside every run of the other games | Accepted; amends ADR 0169; amended by ADR 0174 and ADR 0175 |
| [0173](0173-the-model-runs-in-a-process-of-its-own.md) | The model runs in a process of its own | Accepted; amends ADR 0161 and ADR 0163 |
| [0174](0174-a-play-is-first-shown-at-a-thousand-runs.md) | A play is first shown at 1,000 runs | Accepted; amends ADR 0172 |
| [0175](0175-quiet-time-goes-to-the-games-that-stay-as-they-are.md) | Quiet time goes to the games that stay as they are | Accepted; amends ADR 0163 and ADR 0172 |
| [0176](0176-an-unlisted-kicker-is-matched-to-his-club.md) | An unlisted kicker is matched to his club, and a missing one is average | Accepted; amends ADR 0170 |
| [0177](0177-the-live-odds-are-kept.md) | The live odds are kept | Accepted; amends ADR 0138; amended by ADR 0193 and ADR 0197 |
| [0178](0178-one-pool-for-season-and-live-odds.md) | One pool of workers for the season and the live week | Accepted. Extends ADR 0173 |
| [0179](0179-the-matchup-page-follows-commits.md) | The open matchup page follows saved answers | Accepted; amends ADR 0166; amended by ADR 0193 |
| [0180](0180-the-page-s-projected-totals-are-the-model-s.md) | The matchup page's projected totals are the model's | Accepted; amends ADR 0169; amended by ADR 0181 |
| [0181](0181-the-margin-dial-shows-the-average.md) | The margin dial shows the average margin | Accepted; amends ADR 0180 |
| [0182](0182-keep-live-injury-reports.md) | Keep live injury reports separately from player stats | Accepted. Amends ADR 0165 |
| [0183](0183-live-injuries-and-returns.md) | Live injury reports change who can play the remaining snaps | Accepted |
| [0184](0184-missing-carries-and-targets.md) | Fill the missing player's role on each simulated play | Accepted |
| [0185](0185-recent-usage.md) | Use the order of opportunities to forecast remaining work | Accepted |
| [0186](0186-quarterbacks-in-relief.md) | Play the remaining downs with the quarterback taking them | Accepted |
| [0187](0187-short-yardage-runners.md) | Place a specialist’s projected carries by distance to go | Accepted |
| [0188](0188-quarterback-keepers.md) | Use the club’s earlier one-yard runs to assign quarterback carries | Accepted |
| [0189](0189-short-yardage-keepers.md) | Adjust quarterback carries with two or three yards to go | Accepted |
| [0190](0190-quarterback-scrambles.md) | Give the active quarterback his scrambles and separate designed runs | Accepted |
| [0191](0191-designed-run-gains.md) | Use the gain and fumble result to assign quarterback carries | Accepted |
| [0192](0192-forecasts-use-what-improves-them.md) | Forecasts use whatever improves them, and the agent never adjusts one by hand | Accepted; supersedes ADR 0011; amends ADR 0106 and ADR 0154 |
| [0193](0193-what-a-play-did-to-the-odds.md) | The matchup page says what a play did to the odds, and how current they are | Accepted; amends ADR 0177 and ADR 0179; amended by ADR 0197 |
| [0194](0194-a-practicing-reserve-player-may-play.md) | A player practicing on injured reserve has a measured chance to play this week | Accepted; amends ADR 0154 |
| [0195](0195-lineups-judged-on-the-simulated-games.md) | This week's lineups are judged on the matchup page's games | Accepted; amends ADR 0111 and ADR 0169; amended by ADR 0198 and ADR 0200 |
| [0196](0196-the-last-play-counts-until-the-next.md) | The last play counts until the next one | Accepted; amends ADR 0168 |
| [0197](0197-the-matchup-page-answers-why.md) | The matchup page shows what moved the odds, play by play | Accepted; amends ADR 0177 and ADR 0193 |
| [0198](0198-a-withdrawn-player-s-game-is-drawn-both-ways.md) | A game is drawn both ways while a withdrawn player may play | Accepted; amends ADR 0169 and ADR 0195; amended by ADR 0199 |
| [0199](0199-a-doubtful-starter-s-backup-has-the-passes.md) | Where a starting quarterback in doubt sits, his backup has the passes | Accepted; amends ADR 0198 |
| [0200](0200-simulated-managers-decide-at-each-kickoff.md) | Simulated managers decide at each kickoff and can add cover | Accepted; amends ADR 0169 and ADR 0195 |
| [0201](0201-a-player-in-doubt-can-have-a-limited-role.md) | A player in doubt can have a limited role in simulated games | Accepted |

An unresolved choice is not an ADR until it is decided; it is an issue.
