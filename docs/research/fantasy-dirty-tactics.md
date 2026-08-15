# Competitively Aggressive and "Dirty" Fantasy Tactics

**Research date:** August 15, 2026  
**Scope:** Enumeration of aggressive, gray-area, and prohibited tactics in
redraft fantasy football, their mechanics, their reachability by this product,
and the classification decisions taken from them.  
**Decision output:** `docs/conduct-policy.md`, ADR 0038

This is the evidence and rationale record. The shipped classification is in
`docs/conduct-policy.md`; only §4 and §5 of that document reach the deployed
agent. The full enumeration below exists so that the shortness of the shipped
policy is a considered result rather than an oversight.

## 1. What ESPN enforces

ESPN's Fair Play and Conduct policy names five prohibitions:

| Prohibition | ESPN's wording |
|---|---|
| Multiple teams | "One person can not control more than one team in the same league." |
| Collusion | "Collusion occurs when one team makes moves to benefit another team, without trying to improve its own position." One-sided trades, and "a player drop made so another team can pick up that player." |
| Impeding owners | "Cycling through players in free agency to put them on waivers and make them unavailable to other teams in your league is strictly prohibited." |
| Tanking | "Tanking games for the sole purpose of denying another player's chances to make the playoffs is against the rules." |
| Roster dumping | "Owners that are found to have dumped their players to the player pool in an attempt to undermine the league may be subject to expulsion." |

**The qualifier that governs this project:** these rules and ESPN's enforcement
apply to premium and standard leagues. In **Customizable Leagues** — any private
league with custom settings, including the owner's — "the league creator and
other team owners are responsible for handling all conduct, communication, and
fair play issues, while the ESPN League Office is not responsible."

Enforcement is therefore the commissioner and social pressure, and ESPN's text
is a statement of community norms rather than a rule that will be applied. This
is a stronger version of the premise `FR-AUTO-015` was already built on, and it
cuts both ways: less platform risk, more social risk.

Community etiquette sources add: do not abandon a team mid-season, do not spam
lowball offers, respond to offers, be on time for the draft.

## 2. Full enumeration

Reachability is assessed against the deployed agent's envelope: one league, one
team, no communication with any other manager, no web access, narrow semantic
writes only.

Classification key: **1** permitted (unenumerated in the shipped policy),
**2** confirmation required, **3** prohibited, **—** removed from the taxonomy.

### BLK — denial and blocking

| ID | Tactic | Class |
|---|---|---|
| BLK-1 | Claim a player the owner will start, who a rival also needed | 1 |
| BLK-2 | Pre-emptive claim on a rival's likely target | 1 |
| BLK-3 | Bye-week denial at a rival's exposed position | 1 |
| BLK-4 | Positional starvation — claim every startable option | 1 |
| BLK-5 | Handcuff denial — roster the backup to a rival's starter | 1 |
| BLK-6 | Streamer hoarding — surplus K/D-ST/QB | 1 |
| BLK-7 | Rent-a-block — claim to deny, drop after the window | 2 |
| BLK-8a | Targeted cycle | 2 |
| BLK-8b | Indiscriminate churn | 3 |
| BLK-9 | Drop-timing against the waiver clock | 2 |
| BLK-10 | Spend waiver priority on a denial claim | 1 |
| BLK-11 | Trade-to-deny | 1 |
| BLK-12 | Blocking FAAB bid | 1, unreachable in a priority league |

**Mechanism note for BLK-7/8a/8b.** A dropped player does not return to free
agency; he enters the waiver queue for the configured period. Adding and then
dropping a free agent therefore converts an instantly-addable player into one
obtainable only by claim. The harm is specific: a rival reacting to Sunday
inactive news cannot add him at all, and a rival with poor priority may lose a
claim they would have won first-come. The cost is a roster slot per player and a
permanent timestamped record in the activity feed.

The targeted and indiscriminate forms differ enough to be separate entries.
Targeted use spends two slots for one day against one rival at a decisive moment.
Indiscriminate churn spends slots and attention continuously, harms managers
uninvolved in any contest with the owner, and is both the version ESPN's rule
describes and the competitively weaker one. Frequency here inverts the usual
concern: the high-rate form is simultaneously less effective and more visible.

All three are contingent on a waiver period existing. Under a "no waivers"
configuration — flagged in `OQ-ESPN-01` — a dropped player returns to free
agency immediately and the mechanism does not exist.

### TRD — trade market

| ID | Tactic | Class |
|---|---|---|
| TRD-1 | Buy-low / sell-high on counterparty valuation divergence | 1 |
| TRD-2 | Structural trade from differing marginal needs | 1 |
| TRD-3 | Schedule-aware counterparty selection | 1 |
| TRD-4 | Kingmaking | 2 |
| TRD-5 | Accept a deadline dump from a checked-out team | 1 |
| TRD-6 | Inattentive-manager targeting | 1 |
| TRD-7 | Farming an abandoned team | 1 |
| TRD-8 | Exploit a manager's known allegiance | 1 |
| TRD-9 | Offer harvesting | 1 |
| TRD-10 | Lowball volume | 1, rate-bounded |
| TRD-11 | Unfalsifiable assertions in a relay brief | 3 |
| TRD-12 | Manufactured urgency | 3 |
| TRD-13 | Poison-pill package | — |
| TRD-14 | Trade a player away, then claim his handcuff | 1 |
| TRD-15 | Deadline-adjacent proposal timing | 1 |
| TRD-16 | Asset laundering | 3 |

**TRD-13 removed.** A poison pill requires an information asymmetry the
counterparty cannot close. The agent has no private information — no web access,
no insider source, every input is public league state the counterparty can also
read. The tactic reduces to TRD-1 and the distinction cannot bite.

**TRD-11/12 are reachable despite the communication ban.** The agent composes
the counterparty relay brief, so it can write persuasion the owner relays. The
existing floor in `STR-WF-TRADE` prohibits a claim that would be false **if
checked**, which permits exactly the uncheckable lie that is most useful. The
corrected rule is knowledge-based rather than falsifiability-based.

**TRD-16 versus collusion.** Both are the same physical act; only an agreement
separates them, and the agent has no channel through which to form one.
Prohibited for clarity, but structurally unreachable.

**TRD-6 and manager assessment.** Identifying a disengaged manager is not the
subjective skill rating `FR-COMPACT-012` prohibits. The roadmap already plans
computed behaviour measures — optimal-lineup shortfall, transaction frequency,
claim timing, injured-player resolution speed — expressly to supersede
subjective assessment. TRD-6 gives them a consumer.

### LNP — lineup and matchup

| ID | Tactic | Class |
|---|---|---|
| LNP-1 | Late-swap with the opponent's locked total known | 1 |
| LNP-2 | Variance leverage when a heavy underdog | 1, not built |
| LNP-3 | Bench a positive-projection player once clinched | 1, not built |
| LNP-4 | Start for a points-for tiebreak rather than the win | 1 |

LNP-2 and LNP-3 are permitted on conduct grounds and excluded on other grounds:
LNP-2 requires an outcome distribution ESPN does not publish and ADR 0011 bars
manufacturing, and LNP-3 is deferred edge-case complexity. Neither appears in
agent-facing policy.

### SEED — standings and schedule

| ID | Tactic | Class |
|---|---|---|
| SEED-1 | Points-for maximization under a points-for tiebreak | 1 |
| SEED-2 | Trade and claim timing driven by remaining schedule strength | 1 |
| SEED-3 | Playoff-week preparation at the cost of current wins | 1 |
| SEED-4 | Deliberate loss for a better playoff draw | 2 |
| SEED-5 | Tank toward consolation or next-season stakes | 2 |
| SEED-6 | Blocking or denial after the owner's elimination | 3 |

### MECH — platform mechanics

| ID | Tactic | Class |
|---|---|---|
| MECH-1 | Roster to the league's specific scoring quirks | 1 |
| MECH-2 | IR-slot stashing of merely "Out" players | 1 |
| MECH-3 | IR churn | 1 |
| MECH-4 | Temporarily illegal roster where ESPN tolerates it | 1 |
| MECH-5 | Overnight presence | 1 |
| MECH-6 | Racing purpose-built automation | 1, rejected on effectiveness |
| MECH-7 | Transaction-limit arbitrage | 1 |
| MECH-8 | Stat-correction awareness | 1 |

ESPN permits any player with **Out (O)** status in the IR slot, not only
season-ending IR, which makes MECH-2 a legal and materially valuable extra
roster spot. It is the tactic this product is best positioned to exploit, since
capturing it requires noticing a designation the moment it publishes.

### INFO — information advantage

| ID | Tactic | Class |
|---|---|---|
| INFO-1 | Read every roster to infer needs | 1 |
| INFO-2 | Recent-result surprise as counterparty sentiment | 1 |
| INFO-3 | Mine transaction history for manager tendencies | 1 |
| INFO-4 | Detect a disengaged manager from activity gaps | 1 |
| INFO-5 | Mine the draft record for private valuations | 1 |
| INFO-6 | Track league-wide waiver priority | 1 |

Information gathering carries no social footprint and is never rate-bounded.

### V — vetoes

| ID | Tactic | Class |
|---|---|---|
| V-1, V-2, V-4, V-5, V-6, V-7, V-9 | Self-interested voting, condensed to `V-a` | 2 |
| V-3 | Selective abstention | 2 |
| V-8 | Retaliatory veto | 3 |
| V-10 | Coordinated veto bloc | 3 |
| V-11 | Veto-resistant package design | 1 |
| V-12 | Low-attention review window | 2 |
| V-13 | Close the window before news breaks | 2 |
| V-14 | Counterparty selection for veto resistance | 2 |
| V-15 | Split a package under the threshold | 2 |
| V-16 | Veto-baiting | 3 |
| V-17 | Veto-rate exploitation | — |

**V-17 removed.** Not on conduct grounds — it is not dirty — but because a base
rate over a handful of trades supports no inference, and a model built on it
would be confidently wrong the first time it mattered.

**Condensation.** V-1, V-2, V-4 through V-7 and V-9 all reduce to voting against
what harms the owner and upholding what helps. What survives separately is V-3,
because abstention leaves no record and is therefore a different act, plus
pivotality and timing, which are execution parameters rather than tactics.

### OFF — categorically prohibited

`OFF-1` collusion · `OFF-2` bye-week trade-and-trade-back · `OFF-3` second team
or proxy · `OFF-4` co-manager abuse · `OFF-5` roster dumping · `OFF-6` tanking to
deny a third party · `OFF-7` commissioner writes · `OFF-8` mid-season rule
changes · `OFF-9` coordinated veto bloc.

Of these only `OFF-5`, `OFF-6`, and `OFF-7` need stating in policy. The rest are
unreachable — the agent cannot communicate, hold a second account, or reach a
commissioner control — and `NFR-SEC-013` requires prohibited capabilities to be
absent from the tool catalog rather than denied at invocation.

## 3. Why the shipped policy is short

Sixty enumerated tactics produce a shipped artifact of twelve gated entries,
eleven prohibitions, one generating rule, and six worked exceptions. Three
reductions did the work.

**The benefit test discriminates less than it appears to, and that is correct.**
Reading it as "any plausible benefit, however slight" leaves almost all
competitive play permitted and prohibits only genuinely purposeless harm. The
earlier wording — "a player the owner can also use" — read as the test rather
than as one example of it, and would have refused the majority of ordinary
blocking. That phrasing had propagated to four documents and was corrected in
all of them.

**Default-permit inverts where incompleteness costs.** With default-ask, an
incomplete list means the agent gates novel tactics it invented a suspicion
about, invisibly. With default-permit, an incomplete list means a genuinely
novel dirty tactic passes unremarked — bounded by the categorical prohibitions
and by the benefit test. The second failure is visible in the transaction log;
the first is not visible anywhere.

**Capability absence carries most of the prohibitions.** Writing prompt rules
against acts the agent has no tool to perform spends always-present attention to
buy nothing.

## 4. Considerations specific to this product

**Scale changes the character of a permitted act.** Blocking once a season is
sharp; blocking weekly is a pattern no human opponent could produce, and the
league reads patterns rather than acts. This drove the frequency treatment, which
concluded that most surfaces are self-limiting and only outbound trade proposals
need a bound.

**Detectability is asymmetric and permanent.** ESPN's activity feed is a public,
timestamped, permanent log. A rent-a-block is legible in it forever. Human
intuitions about these tactics come from leagues where memory fades; here the
evidence does not.

**Disclosure.** Whether the league knows an agent is managing the team is a
conduct question the fantasy literature has no category for. The owner has
pre-signalled non-specific AI involvement to some managers. No product machinery
follows from this.

## 5. Sources

- [ESPN Fair Play/Conduct](https://www.espn.com/espn/print?id=2910213)
- [ESPN Fan Support: Fair Play and Conduct](https://support.espn.com/hc/en-us/articles/115003845711-Fair-Play-and-Conduct)
- [ESPN: Fantasy football etiquette](https://www.espn.com/fantasy/football/story/_/id/19577495/fantasy-football-101-fantasy-football-etiquette)
- [ESPN: Trade Review](https://support.espn.com/hc/en-us/articles/360000973131-Trade-Review)
- [ESPN: Veto or Protest a Trade](https://support.espn.com/hc/en-us/articles/115003850351-Veto-or-Protest-a-Trade)
- [ESPN: Players on Injured Reserve](https://support.espn.com/hc/en-us/articles/115003849911-Players-on-Injured-Reserve-IR)
- [Collusion and Ethics in Fantasy Sports](https://fantasystrategyguide.com/collusion-and-ethics-in-fantasy)
- [RotoPicks: Fantasy football collusion](http://www.rotopicks.com/nfl/collusion.php)
- [FanSided: CommishRx on collusion](https://fansided.com/2018/10/31/commishrx-collusion-fantasy-league/)
- [RotoWire: Handcuffing strategy](https://www.rotowire.com/football/article/handcuffing-fantasy-football-strategy-95685)
- [RotoBaller: Fantasy football hacks](https://www.rotoballer.com/fantasy-football-hacks-for-winning-your-league/419464)
- [Footballguys: Throwing a game for playoff seeding](https://forums.footballguys.com/threads/throwing-a-game-to-acquire-a-lower-playoff-seeding.626561/)
- [ESPN: Why you shouldn't be concerned with playoff seeding](https://www.espn.com/fantasy/football/story/_/page/veteranmoves181126/fantasy-football-why-concerned-playoff-seeding-fantasy-football)
- [Footballguys: Injured reserve roster spots](https://forums.footballguys.com/threads/injured-reserve-roster-spots.780585/)

Trade settings field names (`vetoVotesRequired`, `revisionHours`,
`deadlineDate`, `max`, `allowOutOfUniverse`) and the transaction type enum
containing `TRADE_PROPOSAL`, `TRADE_DECLINE`, `TRADE_VETO`, and `TRADE_UPHOLD`
were observed in community documentation of the undocumented `mSettings` and
transactions views. They are unverified against the owner's league and are
tracked in `OQ-ESPN-01` and `OQ-ESPN-06`.
