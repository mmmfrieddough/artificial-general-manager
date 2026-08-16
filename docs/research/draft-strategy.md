# Draft Strategy Research

**Research date:** August 1, 2026
**Scope:** Allocation and structure in season-long redraft snake drafts. Player
evaluation is explicitly out of scope.
**Status:** Research input. Not a specification, and it authorizes no feature.
**Related:** `docs/strategy-spec.md` §2 (`STR-EDGE-*`) and `STR-WF-DRAFT`,
ADR 0011, ADR 0033, ADR 0036, ADR 0037
**Promoted to specification:** August 2, 2026, as `STR-WF-DRAFT`. This document
remains evidence and history, not a competing instruction.

## 1. Objective and boundaries

This session answers: what are strong drafters actually optimizing, where is
the repeatable edge, and which parts of it are computable — under the
constraint that this product may not construct a competing player forecast.

The admissibility filter agreed before the session:

- **In scope:** allocation and structure — value over replacement, tier
  structure, roster construction, run timing, opponent inference, snake
  position dynamics.
- **Out of scope:** which players are good. No rankings, sleepers, busts,
  breakouts, or named-player claims appear below.
- **Deferred:** the ESPN artifact taxonomy and API. This document uses neutral
  vocabulary — **value signal** and **price signal** — and does not bind either
  to a concrete ESPN artifact. That binding is the later API session's job.

Two vocabulary terms used throughout:

- **value signal** — a per-player projected-points estimate. For this product it
  will be ESPN's, under ADR 0011.
- **price signal** — what the room will charge, expressed as a draft position.
  ADP is the public instance. A price signal is a market observation, not a
  forecast, and is therefore admissible under `STR-EDGE-04`.

### 1.1 Evidence states

Following `FR-REASON-015`, each finding carries one of:

| State | Meaning |
|---|---|
| **Empirical** | Supported by a study with stated data, sample, and method |
| **Methodological** | A definition or construction; says how, not whether it works |
| **Asserted** | Widely repeated in fantasy media without controlled support |
| **Contradicted** | Evidence exists against the common claim |
| **Unresolved** | Load-bearing and unestablished |

Findings that require knowing the *distribution* behind a point estimate — floor,
ceiling, variance, bust rate — are additionally tagged
**[distribution-dependent]**. Those are blocked for this product by
`FR-REASON-011`, which declines to assume the statistical meaning of ESPN's
point estimate, and by the roadmap's distribution-dependent-strategy entry
pending `OQ-ESPN-03`. They are recorded so they are not silently imported.

One further admissibility rule, carried over from the July 2026 strategy
research: **evidence from another fantasy format transfers only when the
underlying decision principle transfers.** Much of the available draft analysis
is drawn from best ball, where there are no waivers and the draft is the entire
game. A claim that depends on that absence does not survive the move to managed
redraft.

## 2. Executive conclusion

Four findings dominate, and three of them cut against building an elaborate
draft optimizer.

1. **The measured gap between naive and optimal drafting is small.** The one
   quantitative optimization study located estimates that a straight
   ranking-walk autodraft loses roughly 5 points per game against
   dynamic-programming-optimal play, which the author places "well within noise
   of the projections themselves," and finds that a depth-2 lookahead already
   captures essentially all of the available gain. **[Empirical, single
   hobbyist analysis, unrealistic opponent assumption]**

2. **The largest observed differences came from roster composition, not
   pick-by-pick optimization.** The strongest study located found that the three
   most common 15-man compositions — which matched contemporary expert advice —
   won about 50% of games, while eight less common compositions exceeded 50%,
   systematically by rostering more RB/WR and fewer K/DEF. **[Empirical]**

3. **The exploitable inefficiency is behavioral and structural, not
   evaluative.** The same study found strong herding — a manager's pick is
   materially influenced by the immediately preceding competitor's pick — and
   that only 27 compositions accounted for 95% of all teams. Both are edges
   available without any disagreement about player quality. **[Empirical]**

4. **Almost every popular "strategy" is asserted rather than demonstrated, and
   the one well-documented cohort inefficiency is reportedly closing.** The RB
   dead zone was visible in 2018–2022 data and is now reported to be
   disappearing because ADP corrected. Cohort-level inefficiencies are arbitraged
   away; structural ones are not. **[Empirical then Contradicted]**

Taken together: the draft edge available to this product is most likely
concentrated in a handful of structural decisions — replacement-level
discipline, tier-break timing, and run timing — rather than in per-pick
optimization. That is a materially smaller target than the framing "there must
be a lot of meta-strategy here" suggests, and it should inform scope before any
feature decision.

**Finding 2 is weaker than its prominence suggests, and §7 qualifies it.**
Composition was measured on the *post-draft* roster against a *full-season* win
rate in an observational sample, so it plausibly proxies manager engagement
rather than causing wins. It is admissible as corroboration of the K/DEF
conclusion a VORP baseline reaches mechanically, and it supports **no roster
composition target by count**.

## 3. Value-based drafting and replacement level

**Core construction** **[Methodological]**

```text
VOR(player) = projected points(player) − projected points(replacement at position)
```

A projection is not a value. Value requires a positional baseline, because 300
points from a QB and 300 from a TE are not interchangeable when the QB pool is
deep and the TE pool is not. This is the same shape as the product's existing
in-season scarcity calculation in `docs/product-spec.md` §5.4.1, which already
defines a replacement baseline and value over replacement.

**Where the baseline is drawn is the entire debate.** Four conventions were
found, and they produce materially different boards:

| Convention | Baseline | Effect |
|---|---|---|
| **VOLS** (value over last starter) | Best player not in anyone's starting lineup | Inflates elite starters, minimizes bench value |
| **VORP** (waiver baseline) | Best player expected to go un-rostered | Depresses elite starters, inflates bench depth |
| **BEER / man-games** (Dupont, 2012) | Aggregate player-games needed across the season, accounting for byes and absence | Balanced; explicitly supply/demand rather than rank |
| **BEER+** | Proportional blend, reported around 40% VOLS / 60% BEER | Corrects BEER's undervaluation of elite starters |

**[Methodological]** for all four. No controlled comparison of these baselines
against realized outcomes was located. One prominent VOR explainer that
recommends the approach contains no empirical validation at all — no controlled
study, no historical performance comparison. The absence is worth recording
because the technique is presented across fantasy media as settled.

**Parameter sensitivity — the load-bearing point for this product.** Replacement
level is a *function of* league size, starter requirements, and scoring. It is
not a property of a player. Twelve teams starting one flex and twelve starting
two superflex produce different boards from identical projections. Any research
output here must therefore be **structural — how value responds to these
parameters — not a board.** This matches `FR-REASON-014`: the handbook explains
what a setting means, live league state supplies the value.

The one place a genuine effort branch exists is **superflex/2QB**, which changes
QB replacement level enough to be nearly a different game, and to a much lesser
degree TE-premium scoring. Everything else parameterizes cleanly.

**BEER's injury handling is notable.** It sets the baseline using expected
*games played* rather than season totals — cited figures are roughly 15 games
for top QBs, 13 for top RBs, 11 for RBs ranked 40–50. This is the same concern
ADR 0033 addresses with ESPN's published flat positional games-missed factor.
The two are compatible: ADR 0033's converted expected-points figure is the
correct input to a VOR calculation, and using it is a unit conversion rather
than a disagreement with the value signal. **[Methodological]**

BEER+'s further "risk-adjusted valuation" using a Sharpe-ratio-style positional
variance term is **[distribution-dependent]** and unavailable to this product.

**ESPN does not do any of this.** Measured against the live 2026 board,
`docs/research/espn-draft-api.md` §9.3 finds that ESPN's draft rank is
reproduced to 7.7% discordance by a four-parameter model — raw projected points
for RB/WR/TE with no positional adjustment at all, plus a flat ~110-point
quarterback discount. The implied baselines correspond to no league
configuration: zero for RB/WR/TE, and the 34th quarterback for QB.

Two consequences for this section. First, the baseline debate above is a debate
this product would be *entering*, not inheriting — the platform supplies no
replacement-level opinion to defer to. Second, ESPN's projections **are**
league-applied to exact per-stat scoring (§8.1 of that document), so the inputs
for a proper VOR calculation are available and precise even though ESPN itself
does not perform one.

## 4. Value over next available, and run timing

This is the most computationally interesting finding and the cleanest fit to
"hard for a human in real time."

**VONA** — value over next available — is the gap between a player available now
and the best player expected to be available at the same position at your *next*
pick. **[Methodological]**

```text
VONA(player) = projected points(player)
             − projected points(best at that position expected to survive to my next pick)
```

Its properties matter:

- It cannot be precomputed. It is a function of live board state and only exists
  during the draft.
- It is zero when a comparable player will still be there next turn, which
  formalizes "you can wait."
- It requires an **opponent model** — an estimate of which players are taken in
  the intervening picks.

**The snake-specific refinement** looks ahead approximately one round
(N = league size) per position, estimates intervening opponent picks from
smoothed projections, identifies which position loses the most value before your
next turn, and — importantly — adds only a *fraction* of that opportunity cost to
the baseline value, explicitly to avoid overreacting. **[Methodological]**

That fractional damping is a design detail worth carrying forward. A naive VONA
implementation chases whichever position is thinnest and produces exactly the
positional panic the behavioral evidence in §7 identifies as a common human
error.

**Run dynamics** are the same calculation stated informally: it does not pay to
pick at the *end* of a positional run, a recent uptick in picks at a position
predicts continuation, and a position already run on is where value returns.
**[Asserted]**, but note that the herding finding in §7 is direct empirical
support for the underlying mechanism — runs happen because managers imitate the
preceding pick.

**Assessment:** VONA plus an opponent model is a genuinely deterministic
calculation over the value signal and the board. It requires no independent
player forecast. It is the strongest single candidate for a computable draft
edge, and it is precisely what a human cannot do reliably under a 90-second
clock across 10–14 competing positions.

## 5. Tiers

Tiers group players whose expected outcomes are close enough that the choice
between them is not meaningful, so that the operative question becomes "will any
member of this tier survive to my next pick" rather than "which of these two is
better."

**Two constructions were found:**

- **Analyst-authored tiers**, built from role certainty, volume path, and ceiling
  access, with breaks placed at nameable risks. **Inadmissible for this product**
  — these are player-evaluation judgments and importing them is competing-forecast
  construction under ADR 0011. Ceiling access is additionally
  **[distribution-dependent]**.
- **Computed clustering**, e.g. Gaussian mixture models over projected points,
  optionally incorporating expert-rank dispersion. **[Methodological]**
  Admissible in its projections-only form, since it is arithmetic over the value
  signal. The located implementation chose its cluster count without stated
  justification, which is a real methodological gap: the number of tiers is a free
  parameter that materially changes the advice.

**A simpler admissible construction exists.** Tiers are ultimately gaps in the
sorted value signal, and gap detection over a sorted projection list is
deterministic, explainable, and needs no clustering library. This is the same
shape as the existing `pool outlier gap` calculation already defined in
`docs/product-spec.md` §5.4.1.

**The user's "too good to pass up" question is a tier-break question,** and it
resolves without any new concept: take the last player before a break when the
break is large relative to what your next pick can recover, which is VONA
restated. The two ideas are the same calculation viewed from different sides.

## 6. Positional structure

**Value curves differ in shape by position.** **[Empirical]** RB, WR, and TE show
steep cliffs between top performers; QB, K, and DEF decline closer to linearly.
This is directly measurable from the value signal and requires no outside
opinion — it is a property of the projection distribution across a position,
computable at draft time.

That single fact does most of the work usually attributed to strategy names. A
position with a steep early cliff and a shallow tail rewards early commitment; a
position with a linear decline rewards waiting. This is the mechanism behind
late-round QB, and it can be *derived* rather than adopted.

**Best player available versus need** **[Asserted]** — the consensus is BPA in
early and middle rounds, with need justified late, and with a stated secondary
argument that surplus at a position converts to trade capital. No controlled
evidence was located for the crossover point. VOR already dissolves most of this
debate: a properly baselined value *is* need-adjusted, because replacement level
encodes how easily the position is filled. "BPA vs need" is largely an artifact
of ranking by raw projected points rather than by value over replacement.

**Structural strategy labels** — Zero-RB, Hero-RB, Robust-RB — are
**[Asserted]** in the located sources, with claimed win rates that are not
traceable to a stated method, and with much of the supporting analysis drawn
from **best ball**, where there are no waivers and the draft is the entire game.
The cross-format rule in §1.1 applies. It does not obviously transfer here,
because the central claim of Zero-RB — that RB attrition can be repaired
later — depends on a waiver wire that best ball lacks and that this product is
specifically built to exploit.

**Assessment:** these labels should be treated as *outputs* of a value curve plus
replacement level, not as inputs. If the value signal in a given season implies
early RB commitment, the board will say so without the label.

**The RB dead zone is the cautionary case.** **[Empirical then Contradicted]**
RBs drafted in rounds 3–6 underperformed their cost across 2018–2022 in a
visible, repeatedly documented pattern. Current reporting says it is
disappearing — because the market read the same analysis and repriced. This is a
clean demonstration that cohort-level inefficiencies in a public market are
temporary, and it argues against encoding any player-cohort rule in
repository-controlled strategy. Structural facts (replacement level, curve
shape, run timing) do not decay this way.

## 7. Human error and opponent behavior

This is where the strongest evidence sits, and it is the counterparty half of
`STR-EDGE-04`.

**Primary source:** an analysis of Sleeper's 2017 season covering 1,350 leagues,
12,590 teams, and 188,426 selections, published in *Judgment and Decision
Making*. **[Empirical]**

Findings:

- **Herding.** Choices are "strongly influenced by the immediately preceding
  choice made by a competitor." When an opponent took a QB early, or any DEF or
  K, subsequent teams became substantially more likely to take that position.
  This is the mechanism behind positional runs and it is measurable live.
- **Narrow strategy range.** Only 27 distinct compositions accounted for 95% of
  15-man rosters, clustering tightly on published expert advice.
- **Common compositions underperformed.** The three most common — matching expert
  recommendations — won about 50% of games. Eight less common compositions
  exceeded 50%, systematically by carrying more RB/WR and fewer K/DEF.
- **Handcuffing showed no measurable benefit.** Only 793 of ~12,000 teams
  attempted it; those that did won 51.04% versus 50.56% — statistically
  indistinguishable. This directly contradicts widely repeated advice and is
  relevant to the product, since handcuff coverage already appears in the
  reference alert set.
- **Value cliffs were not fully exploited.** Managers were sensitive to
  positional value structure but did not act on it to the degree the data
  supported.
- **No NFL-team loyalty bias** was detected, contrary to common assumption.
- **27% of human-managed picks were automated.** Roughly a quarter of the room
  was drafting by ranking-walk rather than by judgment.

**When composition was measured, and why it matters.** Confirmed against the
paper: composition is the **post-draft roster, before the season began** — "the
final compositions of teams, in terms of how many players of each role they
include," captured immediately after the draft. The arithmetic in the study's own
totals corroborates it (12,590 teams × 15 ≈ 188,850 against 188,426 reported
selections). The outcome variable, by contrast, is a **full-season** win rate.

Two consequences, pulling in opposite directions:

- The effect **survives an entire season of waivers and trades** sitting between
  the measured cause and the measured outcome. That is a point in its favour, and
  it answers the obvious objection that a drafted composition is not the
  composition that plays.
- But the study is **observational**, and composition plausibly proxies manager
  engagement rather than causing wins. A manager who finishes a draft holding two
  kickers is plausibly also the manager who stops setting lineups in week 4 —
  and 27% of picks in this sample were automated. The paper itself flags
  post-draft transactions as a limitation. So "carry more RB/WR" risks copying a
  surface marker of an engaged manager rather than an operative cause.

**Therefore it is corroboration, not a primitive.** A VORP board independently
places K/DST near the end of a draft on replacement-level arithmetic alone. The
composition finding agrees with a conclusion the board reaches mechanically,
which is the only weight it should be asked to carry. No RB/WR *count* target
should be derived from it.

**Implication for opponent modeling.** Mid-draft, opponent need is fully
derivable from picks already made plus roster requirements. It requires no
memory, no history, and no manager rating — which keeps it clear of
`FR-COMPACT-012`'s prohibition on manager skill measures. Combined with the
herding finding, the immediately preceding pick is itself a predictive feature.

**Implication for the value of automation.** A meaningful fraction of the room
either autodrafts or drafts within a very narrow band around consensus. That is
the baseline any draft assistance would be measured against, and §8 establishes
what that baseline actually does.

## 8. The autodraft baseline

**ESPN's autopick is a ranking-walk with legality guardrails.** **[Documented,
vendor support material]**

Mechanics as documented:

- For each pick, the system selects the **highest-ranked available player** from
  the applicable list.
- The player **must fit an open roster slot and not exceed roster position
  limits**.
- Managers may supply **custom pre-draft rankings** by drag-and-drop, and may
  **exclude** players entirely.
- Managers may set **position limits** (min/max per position).
- Managers may **designate a position per round**; the default is "Best
  Available."
- In live online drafts, rankings are used **only** when the manager fails to
  pick in time and has nothing queued. The **queue takes precedence**.

**Assessment — this answers the earlier question directly.** ESPN's autopick
does not perform value over replacement, tier-break detection, positional
scarcity weighting, run timing, opponent modeling, or bye distribution. It walks
a ranking and respects slot legality. The user-facing controls (position limits,
per-round designation) are manual approximations of structure that the engine
does not compute on its own.

The available edge over this baseline is therefore **allocation math over the
value signal**, not better player evaluation. That is exactly the class ADR 0011
permits, which is a favorable structural result.

**But calibrate it against §2's first finding.** The DP analysis put the gap
between ranking-walk autodraft and optimal at roughly 5 points per game, inside
projection noise. The edge is real and is of the admissible kind; the evidence
does not support claiming it is large.

## 9. Snake position and the turn

**[Asserted]** throughout; no controlled evidence located.

- The **turn** — back-to-back picks at a round boundary — lets a manager take two
  targets with no opponent pick between them, enabling a positional pairing that
  cannot be broken up.
- Late slots trade access to the top tier for turn pairs; the claimed advantage
  concentrates in the first three rounds.
- Turn managers must plan further ahead, because the gap to their next pick is
  longest.

**Computationally this is not a separate concept.** Pick distance is already the
input to VONA. A turn is simply the case where the gap to the next pick is one,
and mid-round slots are where the gap is largest. A correct VONA implementation
produces turn behavior without any turn-specific rule. This is worth noting
because draft media treats slot strategy as its own discipline; under a value
framework it is a parameter, not a strategy.

## 10. Roster construction, byes, and trade surplus

**Composition targets.** The strongest empirical finding available is §7's:
carrying more RB/WR and fewer K/DEF outperformed the modal composition. Note this
is a claim about *slot allocation across a 15-man roster*, not about players, and
is therefore admissible and directly actionable.

**Bye weeks.** **[Asserted]**, and mostly sourced from best ball. The located
advice ranges from deliberately concentrating byes into one sacrificial week to
avoiding concentration entirely, with no controlled support for either. The
format-transfer caution is severe here: in redraft, byes are repairable through
waivers, which is exactly the capability this product is strongest at. Bye
distribution at draft is likely a minor consideration for this product
specifically, and treating it as a major one would double-count a problem the
in-season system already solves.

**Handcuffing.** Contradicted — see §7. Worth carrying forward, since handcuff
coverage already appears in the product's reference alerts and the evidence for
its value at draft time is negative.

**Drafting for trade.** **[Asserted]** The stated theory is coherent and matches
`STR-EDGE-04`'s structural-edge argument: rosters value the same player
differently, so deliberate surplus at a deep position converts into a needed
scarce piece later. No evidence of efficacy was located.

Two frictions worth recording:

1. It interacts with the existing prohibition on sunk-cost holds
   (`docs/strategy-spec.md` §6, which bars holding on prior draft or FAAB cost).
   If a surplus pick's trade never materializes, the sunk cost must not justify
   holding. The two rules coexist, and `docs/strategy-spec.md` §6 now makes the
   tension explicit under deliberate surplus for trade.
2. It presumes an active trade market. The existing strategy already rates trade
   value as "highly dependent on league activity," so drafting surplus
   *deliberately* for trade inherits that dependency and should not be assumed to
   pay in a quiet league.

## 11. What this research does not establish

- No controlled evidence that any VBD baseline choice improves realized outcomes.
- No controlled evidence for BPA-versus-need crossover, bye distribution
  strategy, snake-slot strategy, or drafting-for-trade.
- No evidence that Zero-RB, Hero-RB, or Robust-RB outperform in **redraft** as
  opposed to best ball.
- No basis for any claim about specific players, and none is needed.
- Nothing about how ESPN's own artifacts are computed. §8 covers only the
  documented behavior of the autopick *engine*, not the provenance of the
  rankings it walks, which remains an API-session question.

## 12. Distribution-dependent findings held out

Recorded so they are not silently imported. Each requires a player-outcome
distribution that ADR 0011 and `FR-REASON-011` do not supply, and each is gated
behind `OQ-ESPN-03` alongside the roadmap's existing distribution-dependent entry:

- BEER+ risk-adjusted valuation (Sharpe-style positional variance).
- Upside/ceiling-weighted allocation across bench slots.
- Bust-rate and hit-rate reasoning for any player cohort.
- Tier construction using ceiling access as a break criterion.
- Any variance-aware argument for Zero-RB or its relatives.

## 13. Candidate open questions

Raised by this research. **Reconciled into the register August 2, 2026** — each
disposition is recorded inline below.

- **Which replacement-level convention should this product use, and is the choice
  material?** VOLS, VORP, and BEER produce different boards from identical
  projections, and no located evidence discriminates between them. A deterministic
  sensitivity check over the owner's actual settings would answer whether this
  matters before any convention is committed.
  **→ Answered by ADR 0036: VORP.** The sensitivity check was run, and the choice
  is material — VOLS and BEER both surface a kicker inside the top 45 while VORP
  places K/DST near pick 130 with no override. Not entered in the register.
- **Does the opponent model need to be better than "everyone walks the value
  signal"?** The DP analysis used exactly that assumption and its author flagged
  it as likely overfitting. The herding evidence suggests a cheap improvement
  exists — weight the immediately preceding pick — but its value is unmeasured.
  **→ Not entered: no agent-side opponent model exists to be wrong.** ADR 0036
  removed the socket, so run detection is an owner activity under `STR-WF-DRAFT`.
  It returns as a design input only if live-draft agency is built (`OQ-DRAFT-C`).
- **How many tiers, and by what rule?** The cluster count is a free parameter that
  changes the advice, and the located implementation did not justify its choice.
  **→ Entered as `OQ-DRAFT-D`, promoted, then largely answered.** It first rose
  to blocking, because ADR 0037 accepts the tier sheet into the initial release
  and `STR-WF-DRAFT` makes the tier break the only stated source of draft
  urgency. ADR 0037 then fixed the rule — a gap exceeding `k` times the median
  gap in a ±`W` neighbourhood within position — and measurement showed the
  threshold is not the sensitive parameter, which is what a cluster count would
  have been. The premise "the free parameter changes the advice" turned out to
  be true of the *normalization* rather than the threshold. Now nonblocking.
- **Is the ~5 points per game figure credible for this league?** It comes from one
  hobbyist analysis with an unrealistic opponent assumption. It is currently the
  only quantitative estimate of the size of the prize, and the scope decision
  arguably depends on it more than on anything else in this document.
  **→ Not entered: the scope decision it would have informed is already made.**
  ADR 0036 sized draft support down to a REST board with no socket, which is the
  cautious branch this figure would have argued for. It is carried forward
  verbatim in `STR-WF-DRAFT` as the stated size of the prize, so the caveat
  travels with the advice instead of sitting in a register.

## 14. Sources

- [Drafting strategies in fantasy football: A study of competitive sequential human decision making — *Judgment and Decision Making*](https://sjdm.org/~baron/journal/22/220318/jdm220318.html)
- [Drafting My Fantasy Football Team With Dynamic Programming](https://approximatemethods.com/fantasy3.html)
- [Guide to understanding the different baselines in Value Based Drafting: VOLS vs VORP vs Man-games (and BEER+) — Subvertadown](https://subvertadown.com/article/guide-to-understanding-the-different-baselines-in-value-based-drafting-vbd-vols-vs-vorp-vs-man-games-and-beer-)
- [Fantasy Snake Drafts and Strategizing for Scarcity — Snake Value Based Drafting — Subvertadown](https://subvertadown.com/article/fantasy-snake-drafts-and-strategizing-for-scarcity----snake-value-based-drafting)
- [Winning Fantasy Football with Projections, Value Over Replacement, and Value-Based Drafting — Fantasy Football Analytics](https://fantasyfootballanalytics.net/2024/08/winning-fantasy-football-with-projections-value-over-replacement-and-value-based-drafting.html)
- [What is value-based drafting? VORP, VONA, VOLS, VBD — FantasyPros](https://support.fantasypros.com/hc/en-us/articles/115005868747-What-is-value-based-drafting-What-do-player-draft-values-mean-VORP-VONA-VOLS-VBD)
- [Fantasy Football Draft Strategy: Value-Based Drafting — FantasyPros](https://www.fantasypros.com/2025/06/fantasy-football-draft-strategy-value-based-drafting-vorp-vols-vona/)
- [Extending the Gaussian Mixture Approach for Fantasy Football Tiering — Scott Rome](https://srome.github.io/Extending-the-Gaussian-Mixture-Approach-To-Fantasy-Football-Tiering/)
- [The Thinking Behind Tier-Based Rankings & Drafting — Fantasy Footballers](https://www.thefantasyfootballers.com/articles/the-thinking-behind-tier-based-rankings-drafting-fantasy-football/)
- [Run the Runs: Timing Picks in Fantasy Football Drafts — Fantasy Footballers](https://www.thefantasyfootballers.com/articles/run-the-runs-timing-picks-in-fantasy-football-drafts/)
- [What is Positional Scarcity Drafting in Fantasy Football? — FantasyPros](https://www.fantasypros.com/2024/08/what-is-positional-scarcity-drafting-in-fantasy-football/)
- [Autopick Draft — ESPN Fan Support](https://support.espn.com/hc/en-us/articles/360000042712-Autopick-Draft)
- [Editing Autopick Draft Strategy — ESPN Fan Support](https://support.espn.com/hc/en-us/articles/360000137872-Editing-Autopick-Draft-Strategy)
- [Updating Your Draft Rankings and Strategy — ESPN Fan Support](https://support.espn.com/hc/en-us/articles/360046492471-Updating-Your-Draft-Rankings-and-Strategy)
- [Online Draft Player Queue — ESPN Fan Support](https://support.espn.com/hc/en-us/articles/360000991011-Online-Draft-Player-Queue)
- [Fantasy football: Three easy tips to win your autodraft — ESPN](https://www.espn.com/fantasy/football/story/_/id/34421375/fantasy-football-three-easy-tips-win-your-autodraft)
- [The Death of the Running Back Dead Zone — Establish The Run](https://establishtherun.com/the-death-of-the-running-back-dead-zone/)
- [How to Draft From Every Spot in a Fantasy Football Snake Draft — Athlon](https://athlonsports.com/fantasy/fantasy-football-snake-draft-strategy)
- [Fantasy Football ADP & How to Use for Drafts — FantasyPros](https://www.fantasypros.com/2025/08/fantasy-football-adp-how-to-use-for-drafts/)
- [How to Use Fantasy Football Projections, Rankings & ADP — Sharp Football Analysis](https://www.sharpfootballanalysis.com/fantasy/how-to-use-fantasy-football-rankings-projections-adp/)
- [Bye Week Strategies for Your Fantasy Football Draft — FantraxHQ](https://fantraxhq.com/bye-week-strategies-for-your-fantasy-football-draft/)
