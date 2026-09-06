# ESPN Mechanics Handbook: Acceptance Review

**Review date:** September 6, 2026
**Method:** A fresh session, not the one that authored the handbook. Every one
of ESPN's 144 Fantasy Football help-center articles was re-fetched through the
Zendesk public API and every claim in the fifteen modules was re-read against
the live text of the articles it cites, together with the projection guide PDF.
No live league was read; the September 1 observations are taken as recorded.
**Status:** The review this handbook's own conventions require before promotion.
It accepts the modules as corrected here. Whether the artifact is then installed
in the agent's context is a separate decision.
**Related:** `knowledge/espn-mechanics/`, ADR 0013,
`docs/espn-mechanics-authoring-brief.md`,
`docs/research/espn-mechanics-first-generation-session.md`

## 1. What was checked

Three checks, against 282 claims across fifteen modules.

**Claims against primary evidence.** Every claim was re-read against the live
text of every article it cites. This is the whole corpus rather than a sample:
the article bodies arrive as JSON in two requests, so reading all 144 costs
little more than reading a sample of them, and a sample would have found the
retired article only by luck.

**Domain coverage.** Every domain the authoring brief enumerates resolves to a
module whose claims state the mechanic, the settings that control it, its
timing, what the platform enforces, how it fails, and what is unknown.

**No implied web or repository-write capability.** No module tells the agent to
consult ESPN's help centre, look something up, or update the handbook. Searching
for that phrasing returns nothing outside the frontmatter dates.

## 2. What the corpus did between August 15 and today

The category still holds 144 articles, and the membership moved.

| | |
| --- | --- |
| Cited articles whose text was republished on August 18 | 19 |
| Claims resting on those | 93 |
| Cited articles retired from the category | 1 |
| Articles new to the category | 1 |

The nineteen republished articles were re-read in full. **None of them changed a
rule this handbook states.** ESPN edited nineteen articles three days after the
harvest and the mechanics survived intact, which is the useful finding: the
churn is real and it was not, this time, substantive.

The retired article is `360035254612`, the D/ST fumble-recovered explainer,
whose text now lives inside the D/ST Scoring article. `SCOR-C13` cites that one
instead. The new article is Achievements, an app feature with no bearing on
play, and it is excluded with a reason.

`corpus.yaml` now reconciles exactly: 104 cited plus 40 excluded is the 144
live, with no overlap.

## 3. What the review changed

Eight corrections. Every one is a claim that overstated what its source says, a
statement its source does not carry, or a marker missing where a reader meets
the claim.

| Claim | Was | Now |
| --- | --- | --- |
| `LINE-C04`, `LINE-C11` | game start limits cap players whose games have already begun | the setting exists and never locks, and what it caps is never defined. No article carries the old definition |
| `SCHD-C26`, `SCHD-C29` | every football league scores head to head, the knockout league being the one exception | ESPN does state that, and two of its six football formats score weekly all-play, so the scoring type is read rather than assumed |
| `ROST-C16` | without IDP scoring, defensive statistics count toward the total | without IDP scoring, only defensive statistics falling into the league's Miscellaneous categories count |
| `ROST-C15` | a rule for every two-position player | stated for the one two-way player ESPN works through |
| `TRAD-C27` | unresolved: what happens to votes that cannot be cast before the deadline | documented: the deadline ends the voting and the trade processes on schedule. The article's third worked example says so |
| `CORR-C13` | the conflict asserted in the core section without its marker, pointing at a section the shipped artifact drops | stated with its marker, in place |
| `SCOR-C13` | cited an article that no longer exists | cites the article that absorbed it |
| `LSET-C13` | the referendum rule stated with no claim id | a claim, citing the article that carries it |

Two prose pointers to `evidence/` files were restated in place. The agent will
have the modules and not the evidence directory, so a sentence that defers to a
file it cannot open is a dead end at the point of use.

`SCHD-C26` is the one worth a second look. The old sentence named the knockout
league as the single football exception to head-to-head play, and ESPN serves
two all-play football formats. A module that enumerates exceptions is asserting
that the list is closed, which is a stronger claim than it looks.

## 4. What the review did not change, and why

**Two candidates were raised and rejected, and both are worth recording so the
next maintainer does not raise them again.**

ESPN's position-eligibility article says the primary position cannot change once
the season begins and, four lines later, that ESPN reserves the right to change
it. That reads like a contradiction and is not: the same article reserves the
same right two sentences earlier, before it states the in-season rule, so the
reservation is a standing one and the in-season rule is the specific case under
it. Platforms reserve rights they rarely exercise, and marking every such
reservation as a disputed mechanic would spend the `contradictory` marker on
boilerplate and blunt it where rules really are in dispute. `ROST-C07` stays
documented.

The head-to-head statement is the other. ESPN's article is narrower than ESPN's
product, but no second article disagrees with it, so this file's subject, ESPN's
documentation disagreeing with itself, is not what happened. It is an
observation that qualifies a documented sentence, and `SCHD-C29` carries it.

**The two-of-three vote on `IRIL-C15`.** Two articles admit an `O`-tagged player
to the IR slot and one does not, and the module says so rather than counting
votes. That is the correct treatment and it stays.

**The three inferred claims.** Each is an inference from documented text that
says so at the point of use. None is a gap filled with reasoning.

**The fifteen unresolved claims.** Each names something ESPN does not publish.
The review confirmed the silence rather than removing the claim.

**The seven cross-sport articles in O-01.** Still cross-sport, still cited, still
the weakest evidence in the set. The rules they back are unchanged in the
republished text.

## 5. Size

Measured with `o200k_base`, the encoding `tiktoken` assigns to every GPT-5
model, after this review's edits.

| | Characters | Tokens |
| --- | ---: | ---: |
| Modules as authored | 126,189 | 32,752 |
| Full handbook, frontmatter and evidence sections dropped | 74,993 | 17,901 |
| `Core mechanics` sections, each under its module's title | 25,409 | 6,172 |

## 6. How a marked claim reaches the agent

The stripped artifact was assembled and read back, because a claim's marker is
only useful if the reader can act on it. Thirty markers survive the strip. In
every case but one the sentence carrying the marker also states the
disagreement, so the marker qualifies a rule the reader has just been given.

The exception was `WAIV-C32`. Its only appearance in the artifact was a table
cell reading "But see", followed by the marker. Its substance lived in the
`Evidence and unknowns` section, which the strip drops, so the agent was told a
rule was disputed and never told how. That is the same defect as a pointer into
`evidence/`, arriving by a different route, and the caveat is now stated in
shipped prose.

**The claim ids themselves are not resolvable by the agent**, and they are not
free. 337 references cost 1,638 tokens, 9.2% of the artifact, and the tables
that would define them are stripped by design. What the reasoning requirement
needs is the state word, and only 30 of the 337 carry one.

Dropping the ids while keeping the states is a change to the build rather than
to the modules, and the maintainer has decided it should happen. This review
left the modules ready for it: every id in the shipped half now sits in `[ID]`
or `[ID · state]`, so a single rule removes them all, and the one cross-module
reference in another form was removed. Nothing in the shipped prose defers to an
id any more, so removing them leaves no sentence pointing at nothing.

## 7. Limitations a reader should carry

- **This review read documents, not a platform.** It establishes that the
  handbook says what its sources say. It cannot establish that ESPN behaves the
  way its sources describe, and eleven contradictions remain open for exactly
  that reason.
- **Nothing in-season was reachable.** Waiver-run timing, the stat-correction
  window, and same-run claim sequencing need live processing runs.
- **Three contradictions need writes** and stay open: the re-drop boundary,
  `O`-tag IR eligibility, and switching waivers off mid-season.
- **The core extraction is still unevaluated for sufficiency.** Whether the core
  sections answer real questions alone is a judgement about a mode that has not
  been selected.
- **One article was read for its edit date rather than its text**: the
  projection guide is a PDF, and only its methodology block was re-read. That
  block is unchanged; the guide's own date moved to September 2, 2026.

## 8. Outcome

The modules are accepted as corrected. `manifest.yaml` carries `reviewed: true`
and the handbook README no longer disclaims authority.

Acceptance is not installation. What reaches the agent's context, in what mode,
and through which mechanism is a separate decision with its own evidence.
