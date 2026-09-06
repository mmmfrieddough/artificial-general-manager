# ESPN Mechanics Handbook: First-Generation Session Record

**Research date:** August 15, 2026
**Method:** Complete harvest of ESPN's Fantasy Football support corpus through
the Zendesk Help Center public API, plus ESPN's published 2026 projection guide.
**Status:** Observed evidence and a session record. **The handbook it produced
is authored but unreviewed, and it authorizes nothing.** Promotion into the
runtime context path requires the separate review in
`docs/espn-mechanics-authoring-brief.md` §10.
**Related:** `knowledge/espn-mechanics/`, ADR 0013, ADR 0033,
`docs/espn-mechanics-authoring-brief.md`, RM-01, RM-02

## 1. What this session did

It ran the first-generation authoring pass from
`docs/espn-mechanics-authoring-brief.md` and produced the canonical modular
source in `knowledge/espn-mechanics/`: fifteen modules, a manifest, and the
evidence records.

It did **not** build the generated full and core artifacts, write the
validation tooling, or deliver the maintainer skill. Those are issues #80, #81,
and #82, and the brief's §9 list is split across the four of them.

## 2. Sources

**Retrieval.** ESPN's support site runs on Zendesk, whose public Help Center
API returns article bodies and metadata as JSON. Two paginated requests
returned **144 articles across 8 sections** on August 15, 2026, bodies
included — no page was scraped and no article was fetched individually.

The endpoint, the 403-versus-200 result for the rendered pages, and why
`edited_at` matters are recorded in
`knowledge/espn-mechanics/evidence/observations.md` O-03, which is the live
copy. This file is a dated snapshot and will not be updated when ESPN changes
that surface, so O-03 is the one to read.

**Corpus disposition.** All 144 bodies were retrieved and all 144 were read in
full. An earlier draft of this document claimed the same while 43 had in fact
only been triaged by title, section, and keyword search; reading those 43
produced four mechanics, one contradiction (C-11), and a materially sharper
account of C-06, so the shortcut had cost real coverage. The correction is
recorded here rather than quietly fixed.

106 source records exist: 96 support articles back at least one claim, 9 more
are cited only by an evidence record, and one is the projection guide. The
39 that became no source are account recovery, app connectivity, league chat,
team logos, and the migration FAQ. `evidence/corpus.yaml` records the
disposition of all 144 so coverage is checkable rather than asserted, and O-06
covers the two articles in the category that are not about football at all.

**The one non-support source** is ESPN's published 2026 projection guide,
retrieved from ESPN's CDN and dated August 13, 2026. It carries the projection
methodology statement ADR 0033 depends on.

## 3. What was established

278 claims across fifteen modules:

| Evidence state | Claims |
| --- | ---: |
| documented | 243 |
| unresolved | 16 |
| contradictory | 12 |
| observed | 4 |
| inferred | 3 |

Only three claims are `inferred`, which is the number to look at: the brief
forbids promoting an inference to documented fact, and the alternative to
inferring is recording `unresolved`. That is what happened sixteen times.

Every one of the brief's §3 coverage domains is addressed; `manifest.yaml`
carries the domain-to-module map.

## 4. The projection claim ADR 0033 depends on

The brief singles this out, so it gets its own section.

ESPN's 2026 projection guide states, verbatim:

> These are 17-game projections, which is why fringe players have little to no
> projection. Injuries will surely have an impact, so if you're comparing these
> to player props, be sure to factor in that risk. As a baseline, consider
> removing ~2 games worth of stats for QBs, WRs and TE, and ~3 games for RBs.

The claim is therefore **source-published, not derived**, which is what ADR 0033
requires. The positional baseline matches the figures the brief expected: ~2
games for QB, WR, and TE, ~3 for RB.

**One boundary was not crossed.** The statement is published in the draft-kit
projection guide. That guide points readers at "the projections tab inside the
ESPN Fantasy game" but does not say the league-applied in-game projection is the
same series. Whether it is remains unestablished and is recorded as
`PROJ-C07 · unresolved`. Closing it needs an observation, not another document.

## 5. Contradictions found

Twelve, recorded in `knowledge/espn-mechanics/evidence/contradictions.md`.
None was resolved by choosing a reading. Five are worth naming here:

- **C-06, playoff seeding tiebreaker order.** A default exists and the LM may
  change it; sources disagree about what the default is. Three older articles
  say Points For leads, one newer and football-scoped article says head-to-head
  does. Reading an existing league cannot settle it, since a configured value
  does not reveal whether it was ever changed — only a league created and left
  untouched shows the default.
- **C-05, trade review length.** One article states both a configurable 1–3 day
  period and a fixed 48 hours.
- **C-01/C-02, waiver run timing and the re-drop rule.** Three statements of
  the processing window, and two incompatible tests for whether a dropped
  player returns to waivers.
- **C-03, IR/IL eligibility.** Two articles admit an `O`-tagged player to the
  slot; a third says only `IR`/`IL` qualify. Getting this wrong blocks every
  acquisition a team attempts.
- **C-10, whether waivers can be switched off mid-season.** "No Waivers" is
  both an acquisition system locked at the draft and a waiver-period value the
  LM may change at any time.

Two of the twelve are single articles contradicting themselves.

## 6. `OQ-ESPN-05` is unchanged, and now has a negative result

The open question asks whether one team's several claims in a single processing
run are evaluated round-robin or consecutively, and whether that team's
demotion applies before its own later claims in the same run.

**Nothing in ESPN's published material addresses it.** The complete Fantasy
Football corpus was searched; the documentation states that a resolved claim
moves the receiving team to lowest priority and stops there. Secondary sources
assert an answer without citing a primary statement, and none was adopted.

That is a useful negative result rather than a gap: it establishes that no
amount of further document research will close `OQ-ESPN-05`, and that the
passive observation the question already plans for is the only route. Recorded
as `WAIV-C29 · unresolved`.

The related sub-question — whether a run exposes a detectable start, how long
it takes, and whether it varies between leagues — is likewise undocumented
(`WAIV-C30`). ESPN publishes a window rather than an instant, which is
consistent with variation but does not establish it.

## 7. Size

Measured on September 6, 2026 with `o200k_base`, the encoding `tiktoken`
assigns to every GPT-5 model. The session itself had estimated 3.7 characters
per token; the measured ratio is about 4.1, so every figure came in under its
estimate. `docs/context-plan.md` §4 requires measurements rather than estimates
before a mode is selected, and these are the measurements.

Frontmatter and each module's `## Evidence and unknowns` section are maintainer
apparatus with no reader in the agent, so the stripped row is the one to plan
against.

| | Characters | Tokens | Planning range |
| --- | ---: | ---: | --- |
| All 15 module files as authored | 124,230 | 32,294 | 25,000 to 50,000 (`CTX-MECH-FULL`) |
| Full handbook, frontmatter and evidence sections dropped | 73,550 | 17,583 | 25,000 to 50,000 (`CTX-MECH-FULL`) |
| `Core mechanics` sections, each under its module's title | 24,961 | 6,078 | 8,000 to 15,000 (`CTX-MECH-CORE`) |

**The full handbook lands below its planning range** once stripped, and inside
it only as authored. Nothing here argues against the full inclusion
`FR-MECH-004` and ADR 0013 already prefer; it is cheaper than planned.

**The core lands below its floor**, which is the finding worth carrying to #66:
either the core is thinner than the plan assumed, or the plan's floor
was set against a differently scoped extraction. The second reading matters
more than it sounds, because a fallback that is too thin to answer a question
alone is not a fallback. Neither figure decides anything on its own — #66
weighs the whole assembled context, which `docs/context-plan.md` §4 puts at
56k–153k in full mode, against a bootstrap injection cap shared with policy and
both memory layers.

## 8. Limitations a reviewer should weigh

- **Nothing here was verified against a live league.** Every claim rests on
  ESPN's published text. The brief's source priority puts empirical settings and
  state observations third, and this session made none — it had no live-league
  access, and issue #79 carries no `execution:` label.
- **Cross-sport boilerplate.** Seven articles in the corpus contain text
  written for ESPN Fantasy Baseball, six of them backing claims this handbook
  states. Recorded as O-01. The surrounding rule is usually still right, but
  these are the weakest citations in the set.
- **Thirteen of the ninety-seven claim-backing sources were last edited before
  2026**, eight of them in 2020. Lineup lock times, the stat-correction
  deadline, and the D/ST fumble rule all rest on old text. O-02 lists all
  thirteen, and says why nothing keeps that list true.
- **One league's values are absent by design**, per the brief §4. So are
  typical or representative values from other leagues. Where this handbook
  describes a setting, it never says what the setting usually is.
- **The `Core mechanics` sections are an authored extraction and have not been
  evaluated for sufficiency.** Whether they answer real questions without the
  detail modules is a reviewer judgement and a `#66` input.

## 9. Recommended follow-up

The review session's agenda is `docs/espn-mechanics-authoring-brief.md` §10,
which lists seven checks. This session is not entitled to narrow them, so this
is only what §10 could not have known:

- The seven O-01 articles carry cross-sport text and are the weakest citations
  in the set; sample those first.
- Twelve contradictions are recorded, two of them articles disagreeing with
  themselves. C-06 (playoff seeding order) and C-03 (IR/IL eligibility) have
  the largest consequences.
- The core extraction measures below its planning floor (§7), which bears on
  §10's "verifies full/core generation and token measurements".

For other issues:

- **#66** — the core-size finding in §7 is an input to the mode decision.
- **#82** — the maintainer skill should use the API path in O-03; article ids
  are already this handbook's source ids, so a revalidation can re-fetch exactly
  what a claim cites and compare `edited_at` against `publisher_edited`.
- **RM-02** — re-check the §4 projection statement each season. It was current
  on August 13, 2026.
