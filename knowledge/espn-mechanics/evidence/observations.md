# Recorded observations

**Recorded:** August 15, 2026 · **Applicability:** 2026 NFL season

Facts about the *sources* rather than about the game. They exist because
several of them change how much weight a passage deserves, and because the
maintainer skill (issue #82) needs to know how this corpus was reached.

Nothing here is a mechanic. Mechanics live in the modules.

---

## O-01 — Football articles carry cross-sport boilerplate

**Related claims:** `COND-C14`, `LMGR-C23`

Several articles inside ESPN's Fantasy Football category contain text that is
plainly not about football:

| Source | The intrusion |
| --- | --- |
| SRC-HC-115003845711 | Fair Play section H names "ESPN Fantasy Baseball League Manager leagues" |
| SRC-HC-4407164936980 | Position-limit worked example is a baseball 1B/3B player |
| SRC-HC-360000036711 | The same baseball example, repeated |
| SRC-HC-115003850391 | The same baseball example again, in a trades article |
| SRC-HC-47191636761492 | Quotes a notification subject line naming Fantasy Baseball |
| SRC-HC-360000037931 | Salary-cap example names baseball players |
| SRC-HC-360000137872 | Draft-strategy examples are baseball, flagged as applying to all sports |

**Why it matters.** The surrounding rule is usually still correct — ESPN shares
one fantasy platform across sports — but a passage written for another sport is
weaker evidence for a football-specific detail, and a football-specific
exception could be missing from it entirely. Claims resting on these passages
are cited normally but should be first in line for empirical confirmation.

---

## O-02 — A substantial part of the corpus is years old

Articles are presented uniformly as current; only the API exposes an edit date.
**Every** source that backs a claim and was last edited before 2026 — thirteen
of the ninety-seven:

| Last edited | Source | Subject |
| --- | --- | --- |
| 2020-08-18 | SRC-HC-115003938712 | Lineup Lock Times |
| 2020-08-18 | SRC-HC-115003939052 | Roster Dumping |
| 2020-08-18 | SRC-HC-360035254612 | D/ST scoring: fumble recovered versus fumble lost |
| 2020-08-20 | SRC-HC-115003903131 | Fair Play/Conduct (Multiple Teams) |
| 2020-08-20 | SRC-HC-115003915372 | Impeding Other Team Managers |
| 2020-08-20 | SRC-HC-360000139352 | Salary Cap Draft Auto-Offers |
| 2020-08-20 | SRC-HC-360000140911 | Online Draft Player Queue |
| 2020-10-07 | SRC-HC-115003902651 | Roster Settings |
| 2021-07-26 | SRC-HC-360012409372 | Fantasy Football Glossary and Terms |
| 2021-08-05 | SRC-HC-115003927611 | League Types |
| 2025-02-21 | SRC-HC-115003939192 | Roster Slots (Defense) |
| 2025-02-21 | SRC-HC-360000099732 | Scoring & Stat Corrections |
| 2025-12-11 | SRC-HC-115003883612 | Playoff Scoring |

**Why it matters.** Lineup lock behavior, the correction deadline, and the
D/ST fumble rule are all load-bearing and all rest on text five or more years
old. Work this list top-down under RM-01.

It is complete rather than illustrative on purpose: a partial list read as a
priority order sends a maintainer to a 2025 source while a 2020 one under a
live scoring claim goes unvisited.

It is also a query over `publisher_edited` in `sources.yaml` frozen into prose,
so it is only true until a source is added or re-verified. Nothing here can
keep it true — issue #81 should assert it against `sources.yaml` and fail when
they disagree, which is the only version of this that survives being
forgotten.

---

## O-03 — The corpus is reachable through a supported API

**Retrieval used by this session.** ESPN's support site runs on Zendesk, whose
public Help Center API serves article bodies and metadata as JSON:

```
https://support.espn.com/api/v2/help_center/en-us/categories/360000094171/articles.json?per_page=100&page=N
```

Category `360000094171` is Fantasy Football. On August 15, 2026 it held 144
articles across 8 sections, and the paginated listing returned every body in
two requests — no per-article fetching, and no page scraping.

Three properties make this the right retrieval path for the maintainer skill:

- **Article ids are stable** and are already this handbook's source ids, so a
  revalidation can fetch exactly what a claim cites.
- **`edited_at` is exposed**, which the rendered page does not show. It is the
  only way to detect that a source changed under a claim.
- It is a documented interface rather than HTML parsing, so it does not break
  when the site is restyled.

Direct fetches of the rendered `support.espn.com/hc/...` pages returned HTTP
403 during this session; the API returned 200 for the same articles.

---

## O-04 — Veto thresholds are stated in ten-team terms

**Related claims:** `TRAD-C06`, `COND-C07`

Three articles state the veto threshold as "4 out of 10", "at least 4 team
managers", or "four of the ten team managers", alongside the general rule of
50% of teams not involved in the trade. In a ten-team league those agree:
eight uninvolved teams, half of which is four.

The absolute numbers are therefore a worked instance of the percentage rule,
not a separate rule — but they read as fixed, and a league of another size will
not match them.

---

## O-05 — Several articles carry no mechanics at all

`SRC-HC-360049308631` (Acquisition and Waiver Settings) is a single "click
here" link. `SRC-HC-360048828552` (Trade Review setup) has an empty body.
`SRC-HC-360048828792` (IR Settings) is one sentence about LMs adding IR slots.
`SRC-HC-115003845751` (Fantasy Football 101) and `SRC-HC-360012409372`
(Glossary and Terms) are a welcome paragraph and an off-site link respectively.
`SRC-HC-360052266492` and `SRC-HC-360052715971` are video descriptions.

They are recorded in `sources.yaml` with a `limitations` note so that a future
session does not spend time re-opening them expecting content, and so that
their titles are not mistaken for coverage.

---

## O-06 — The Fantasy Football category is broader than football

Of the 144 articles, 39 became no source; `corpus.yaml` lists every one of
them under a stated reason. Most concern account recovery, app connectivity,
league chat, team logos, and the 2026 NFL Fantasy migration — the product's
support surface rather than what the platform enforces. The migration articles
are the borderline group: current and football-specific, but describing a
one-time data import rather than a season mechanic.

**Two articles in the category are not about football at all**, and both are
cited as sources precisely so the exclusion of their content is on the record.
`SRC-HC-47193513759636` and
`SRC-HC-47191913665940` document playoff seeding for H2H Each Category and H2H
Most Categories leagues. They sit in the Fantasy Football category, and both
are substantial and current, so a keyword search for "playoff seeding
tiebreakers" reaches them before it reaches the football article.

The football article states the boundary explicitly: it "applies to H2H Points
leagues with playoff settings, and all ESPN Fantasy Football leagues (which use
the H2H Points format)". That single sentence is the strongest available guard
against importing another sport's rules, and it is why `SCHD-C26` exists as a
positive claim rather than as an absence.

The category is not a reliable filter for sport. Neither is the section. Only
an article's own applicability line is.

`corpus.yaml` records the disposition of all 144 articles — cited, or excluded
with a reason — so that this triage is auditable rather than asserted.
