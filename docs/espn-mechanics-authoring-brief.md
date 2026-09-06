# ESPN Mechanics Handbook: First-Generation Authoring Brief

**Status:** The brief the first-generation handbook was authored against, frozen
on September 6, 2026. Kept because `knowledge/espn-mechanics/` cites its scope
and source tiers; not maintained.
**Authority:** The authoring session must follow the living requirements and
ADRs. This brief supplies the task contract; it is not itself mechanics
authority.

## 1. Objective

Independently research and author the first canonical handbook that teaches an
LLM:

- how fantasy football works at a basic and complete operational level;
- how ESPN Fantasy Football specifically implements it;
- what ESPN enforces mechanically;
- what league settings mean and how selected values affect behavior;
- what commissioners control;
- how conduct guidance and enforcement operate; and
- how edge cases, corrections, unusual games, and uncertainty should be
  understood.

The result must be usable as stable deployed-agent context without runtime web
research and maintainable through repeatable, human-reviewed repository work.

## 2. Required governing inputs

Read before research:

- `docs/product-spec.md` §§5.4–5.6 and §§6.2–6.5;
- `docs/architecture.md` §§3.7–3.9 and §§6–8;
- `docs/testing-strategy.md`;
- `docs/context-plan.md`;
- ADR 0013, ADR 0014, and ADR 0015, which carry the rationale for the handbook
  design this brief implements.

The session must receive or establish:

- the target ESPN fantasy-football season and supported product surfaces;
- final repository output paths;
- manifest and module schemas;
- stable-ID and cross-reference conventions;
- required module headings and templates;
- source-priority and research policy;
- evidence taxonomy;
- claim-attribution requirements;
- coverage and review rubrics;
- build, validation, link-check, and token-measurement commands; and
- the update-report template.

## 3. Scope and coverage

Required domains:

1. Fantasy-football foundations and glossary.
2. League creation and setting categories.
3. Drafts, draft order, keepers, and relevant format distinctions.
4. Scoring and stat categories.
5. Rosters, positions, eligibility, lineup slots, and limits.
6. Lineup changes, kickoff/game locks, postponed/rescheduled games, and
   unusual timing.
7. Player availability states and injured-reserve mechanics.
8. Free agency, waivers, priority, FAAB, claims, drops, processing, and
   tiebreakers. Processing coverage must record: that runs occur nightly
   within a window rather than at a published instant and vary between leagues
   and runs; the waiver period settings including the "no waivers" option that
   makes every available player a permanent free agent; that unclaimed players
   enter a first-come-first-served pool on completion; that a resolved claim
   moves the receiving team to lowest priority; and the documented reasons a
   claim fails for causes other than priority. Two questions are load-bearing
   for `STR-WF-PRIORITY` and currently unresolved: whether one team's several
   claims in a single run are evaluated round-robin or consecutively, and
   therefore whether that team's demotion applies before its own later claims
   in the same run. ESPN's published rules do not address this and secondary
   sources assert an answer without citing one, so it must carry an explicit
   evidence state rather than an inherited assertion, and be resolved from
   observed processing behavior under `OQ-ESPN-05`.
9. Trades, deadlines, review/veto, pending states, cancellation, and
   commissioner controls.
10. Fantasy schedules, matchups, standings, tiebreakers, playoffs, byes, and
    corrections.
11. League-manager powers, platform controls, and what ESPN versus a
    commissioner can change.
12. ESPN conduct/fair-play guidance, enforcement boundaries, and the
    distinction between documented expectations and technical constraints.
13. Stat corrections, canceled/suspended/relocated games, failures, and other
    important edge cases.
14. The semantics of every supported configurable value, without embedding
    one league's selected values.
15. Projection surface semantics: what ESPN's weekly, season, and any
    rest-of-season figures each represent, and their stated methodology. This
    must capture verbatim, with source and date, ESPN's published statement
    that its multi-game numbers are 17-game projections carrying no injury
    discount, together with the flat positional games-missed baseline it
    advises applying — currently ~2 games for QB, WR, and TE and ~3 for RB.
    ADR 0033 depends on this claim being source-published rather than derived,
    so it must carry an explicit evidence state and last-verified date and must
    be re-checked each season under RM-02. Record the semantics only; the
    conversion policy itself is strategy and lives outside the handbook.

For every domain, cover core mechanics, terminology, controlling settings,
lifecycle/timing, legality/enforcement, interactions, failure behavior, edge
cases, and known uncertainty.

## 4. Explicit exclusions

Do not include:

- the owner's league-selected values;
- typical, default, or representative values from other leagues. Describe what
  a setting means, never what it usually is. Actionable consequences such as
  scarcity and replacement level are computed from the actual configuration
  and player pool, so a baseline adds nothing and places values in context
  that are never the correct ones to act on;
- house rules or informal league conventions;
- preferences, manager observations, or personal strategy;
- current player/news data;
- independent performance projections or rankings;
- repository strategy or conduct instructions beyond describing ESPN's
  mechanics and guidance;
- a scraped runtime page corpus;
- copyrighted full-page copies when attributed summaries/evidence records are
  sufficient; or
- inferred claims promoted as documented fact.

Generic mechanics explain what a setting means. Current ESPN tools provide
the active value. Structured installation memory will later provide house
rules and personal/league-specific overlays.

## 5. Research policy

There is no assumed single authoritative ESPN rulebook. Treat that as a
starting orientation, then verify independently.

Use source priority:

1. Current official ESPN Fan Support, product help, and product documentation.
2. Current ESPN fantasy guides or announcements by responsible product
   authors.
3. Sanitized empirical ESPN settings/state/API observations.
4. Current maintained integration source and technical research used as
   behavioral leads.
5. Community reports only for discovering gaps or contradictory behavior that
   must be labeled and independently tested where possible.

For every material claim record:

- claim/section ID;
- source ID and URL or empirical artifact;
- source type and authority;
- access or observation date;
- season/version/applicability;
- evidence state: documented, observed, inferred, contradictory, or unknown;
- concise supporting note;
- conflicts and limitations; and
- last-verified date/revalidation trigger.

Official text can still be incomplete, stale, or inconsistent. Do not erase
conflicts through prose synthesis. Preserve uncertainty and distinguish
platform enforcement, configured behavior, commissioner discretion, and
conduct guidance.

### 5.1 Preliminary source leads

The July 2026 design session collected the ESPN support articles below. They
are **leads, not an answer key** — each was located, not verified, and ESPN
reorganizes and retires these articles between seasons. Verify every one
against the target season, expect some to have moved, and find the additional
sources the coverage in §3 requires.

- [League Manager powers](https://support.espn.com/hc/en-us/articles/360012530592-League-Manager-Powers)
- [League settings and roster lock times](https://support.espn.com/hc/en-us/articles/360012409752-League-Settings-Roster-Lock-Times)
- [Scoring formats](https://support.espn.com/hc/en-us/articles/360003914032-Scoring-Formats)
- [Waivers overview](https://support.espn.com/hc/en-us/articles/360000041152-Waivers-Overview)
- [Waiver order and free-agent budget tiebreaker](https://support.espn.com/hc/en-us/articles/4407164936980-Waiver-Order-Overview-and-Free-Agent-Budget-Tiebreaker)
- [Setting lineups](https://support.espn.com/hc/en-us/articles/115003847311-Setting-Your-Lineup)
- [Position eligibility](https://support.espn.com/hc/en-us/articles/115003849751-Position-Eligibility)
- [Injured reserve](https://support.espn.com/hc/en-us/articles/115003849911-Players-on-Injured-Reserve-IR)
- [Injured reserve and waivers](https://support.espn.com/hc/en-us/articles/360035123032-How-does-the-Injured-Reserve-Injury-List-impact-Waivers)
- [Trade deadline](https://support.espn.com/hc/en-us/articles/115003850331-How-does-the-Trade-Deadline-work)
- [Scoring and stat corrections](https://support.espn.com/hc/en-us/articles/360000099732-Scoring-Stat-Corrections)
- [Fair play and conduct](https://support.espn.com/hc/en-us/articles/115003845711-Fair-Play-and-Conduct)

## 6. Canonical information architecture

Use modular Markdown with a YAML manifest and structured frontmatter. The
logical layout is:

```text
espn-mechanics/
├── manifest.yaml
├── glossary.md
├── foundations.md
├── league-settings.md
├── scoring.md
├── rosters-and-eligibility.md
├── lineups-and-locks.md
├── waivers-and-free-agency.md
├── trades.md
├── injured-reserve.md
├── schedules-standings-and-playoffs.md
├── draft-and-keepers.md
├── corrections-and-unusual-games.md
├── commissioner-and-platform-controls.md
├── conduct-and-enforcement.md
├── evidence/
│   ├── sources.yaml
│   ├── contradictions.md
│   └── observations.md
└── generated/
    ├── full-handbook.md
    └── always-present.md
```

Paths may be refined before authoring, but do not collapse the logical
separation.

Each module requires stable ID, title, topics, applicability, supported
season/version, last verified, evidence IDs, and a maintained `Core mechanics`
section. Use consistent headings for concepts, settings, lifecycle, legality,
interactions, failure behavior, edge cases, and evidence/unknowns.

## 7. Generation and size contract

Author the complete canonical modules first.

The deterministic build must:

1. validate module/frontmatter/evidence schemas;
2. validate stable IDs, ordering, cross-references, and required coverage;
3. concatenate modules into the complete handbook;
4. extract maintained core sections into the always-present artifact;
5. verify that generated artifacts are current and reproducible;
6. check links and evidence references; and
7. measure bytes and tokens using the intended model tokenizer when
   available.

Do not ask an LLM to independently summarize the handbook during each build.
Initial planning estimates are 25,000–50,000 tokens for full and 8,000–15,000
for core; measurements, not these estimates, control evaluation.

## 8. Maintainer skill contract

Create a maintainer-side skill used in human-directed repository sessions,
not by the deployed fantasy agent.

It must support:

- **comprehensive audit:** preseason coverage/source revalidation across all
  modules; and
- **focused correction:** named module, claim, source, contradiction, or
  observed discrepancy.

The skill must:

- read current modules, evidence, generated artifacts, and review history;
- research official sources first;
- state facts it must not infer;
- distinguish every evidence state;
- update canonical and core sections together;
- run deterministic build/validation/link/token checks;
- update affected tests/evaluations;
- produce a human review report; and
- never commit or promote unreviewed research automatically.

Prefer a concise `SKILL.md` with linked references, templates, and
deterministic scripts rather than embedding the full research manual in the
activation file.

## 9. Required outputs

The first-generation session must deliver:

- canonical manifest and glossary;
- complete mechanics modules covering every required domain;
- claim-linked source records with URLs, access dates, authority,
  applicability, evidence state, and last-verified data;
- contradiction, observation, unknown, and coverage-gap records;
- deterministically generated full and always-present artifacts;
- the maintainer skill, references, templates, and validation/build/measurement
  scripts;
- schema, link, stable-ID, coverage, generation-consistency, and token-size
  validation results;
- a source-and-coverage report showing what was and was not established;
- an update/review report listing claims, evidence, unresolved questions,
  limitations, and recommended follow-up; and
- a clean handoff package or instructions for a separate fresh review session.

It must not deliver league-specific values, house rules, personal preferences,
an unreviewed scraped corpus, or inferred claims disguised as established
mechanics.

## 10. Review and acceptance

The authoring session is not self-approving. Prefer a separate fresh review
session that:

- samples claims against primary evidence;
- checks every required domain;
- challenges contradictions and unsupported certainty;
- verifies full/core generation and token measurements;
- runs representative mechanics and distant-attention evaluations;
- checks that core mode, if later selected, can find detailed modules through
  bounded files; and
- confirms no deployed-agent web or repository-write capability is implied.

Only reviewed outputs may be promoted into the runtime context path.
