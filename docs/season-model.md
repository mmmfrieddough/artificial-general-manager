# Season Outcome Model

**Status:** Working notes for a model being built from scratch. Records what has
been decided and what is open; not a specification. Most of it is not built
yet, so a statement here says what the model is to do, not what it does now.

## Purpose

- Evaluates a league position: every team's chance of each outcome (title,
  playoffs, seed), computed and reported the same way for every team. The one
  difference is behavior: our own team always plays optimally, since its moves
  are the ones being decided.
- Used like a chess engine's evaluation. A move (lineup, pickup, drop, trade) is
  worth the change in odds it produces. In the optimal setting the odds are the
  position's "objective" state: every team's chances assuming optimal play, as
  opposed to how managers are expected to actually play, which is the
  behavioral setting's job.
- A move is judged as the move followed by the rules inside the simulation. A
  plan fixed in advance, such as a pickup now and a lineup in a later week, can
  be set whole and judged in full. An option that pays off only through a later
  decision is worth what the rules would make of that decision, so a better
  rule widens what the model can value.

## Decided

- Simulate seasons rather than enumerate them exactly. Exact joint standings
  explode because teams share games, while tiebreakers and projections that
  move during a season are plain rules in a simulation. The run count is the
  dial between accuracy and time. An exact team-by-team tally exists and could
  check the simulation late in the season.
- Simulate as realistically as changes the answers. A decision made inside the
  simulation, by any team in any later week, uses a fast rule rather than the
  model itself, since asking the model would recurse; only the decision being
  made now is judged by comparing title odds. Where it can be, a fast rule is
  also the simple method the agent reads beside the model, and proposes the
  candidates the model compares. A rule also stands in where
  simulating a detail exactly costs more time than its effect on the answers is
  worth. Each shortcut is checked: the run with nothing fixed should match the
  best fixed run, and a fuller run shows what a cost shortcut changes.
- Deterministic: a fixed seed, so the same inputs and number of seasons give
  the same outputs. A call can return a completed prefix while the runner
  continues toward the requested count. A larger target extends the same
  stream, including both sides and the errors of a comparison.
- Moves are compared on shared draws, so the difference between two outputs is
  the move and not luck. Each random number is tied to what it decides, the run
  and the game, player, period, or team it is drawn for, never taken in
  sequence, so two runs that differ by one move share every other draw.
- Matchup chances are an input kept separate from the standings logic.
- One method for each thing. Wherever the model and the rest of the system
  compute the same thing, such as a score's spread, a manager's lineup, or
  ESPN's next projection update, both run the same code, and the agent can call
  it on its own as a simple tool. That holds both ways: what the model's
  managers use is open to the agent, and what the system computes about the
  real league is what the model runs on simulated values. A faster stand-in
  inside the simulation is allowed only as a checked shortcut, as above.
- The live matchup forecast runs the season model through the current week
  and stops. The same players are locked, the same later decisions are open,
  and the same draws give the same scores in both. To ask how the lineups
  would do as set, fix them with overrides.
- No simulated trades for other teams; proposals between other teams are not
  visible anyway (but see Open). Whether our offers are accepted is judged by
  the agent, not modeled. An offer made to us is the agent's decision now, made
  by comparing the run with it accepted against the run without; the run with
  nothing set leaves it open.
- An accepted trade takes effect when ESPN processes it: the acceptance time
  plus the league's review hours, pushed to the end of the scoring period when
  that would outlast a traded player's kickoff. Until then the old rosters play.
- No veto is counted unless one is set, in either behavior setting. Optimal
  managers would veto every trade that hurts them, and a trade both sides like
  usually hurts most of the rest of the league, so that would block nearly
  every trade in a league that votes; real vetoes are too rare to measure. The
  chance a veto stops one of our own trades is the agent's judgment, like
  whether an offer is accepted.
- Generic over league settings: playoff teams, byes, tiebreakers, divisions and
  the rest come from each league's settings, and nothing is sized for one
  league. An option that takes real work and would probably go unused is
  decided case by case; bidding waivers are out of scope.
- Whatever the model takes on unchecked gets an issue in the milestone when it
  is introduced: a figure from earlier research, a placeholder, or a
  simplification. Earlier research often came from quick sessions whose results
  nothing depended on, so each figure is verified before the model's answers
  rest on it.
- Each change to the model names the effects it should now make visible, such
  as a drop costing a chance of losing the player once waivers are simulated,
  and its pull request shows the earlier model missing them and the changed one
  producing them. A behavior test keeps them where that is cheap.
- The model is never a black box. Its outputs give the agent what it needs to
  explain a move: the key thing the move changed, taken back as far as it can
  still be plainly understood to help, how that compares with the alternative,
  and, where the move trades one thing for another, enough to explain both
  sides beside the change in the odds. A change's demonstration includes the
  agent explaining a decision the change affects, and a change whose results
  the agent cannot explain fixes that itself.
- Everything from the outside world can be set for a run: the league's state
  and all its settings, the NFL, and ESPN's figures. So can two of the model's
  own estimates that hypotheticals most often change, a player's chance to
  play and each manager's habits. Anything not set comes from the live state,
  as of now or as of the time asked about. Each of the model's mechanisms
  (injuries, moving projections, simulated waivers, correlation, and the
  estimates of ESPN's coming figure) has an on and off switch, so the agent can
  show how much of a result comes from it. The figures the model learns from
  data, such as a player's spread, cannot be set.
- A choice that can still change before its deadline is the rule's choice by
  default, whatever is set now, and setting it fixes it for the run, which is
  how a specific choice is judged. Past its deadline (a kickoff, a waiver run,
  a trade's acceptance) the state stands as it is. An override that is absent
  leaves a choice to the rule, one that is present fixes it, and one that is
  present but empty fixes it to nothing: no claims, no moves, or an empty
  slot. A lineup decision commits only the players locking at the next
  kickoff; waiting pays only because a manager, our agent included, acts again
  at each later kickoff.
- Every decision is a choice of inputs at one decision point: candidates come
  from the rule, the simple method, the agent, and search tools, doing nothing
  among them, and are compared on shared draws with everything later left to
  the rule. A solver ranks the candidates it is given and decides how many runs
  each needs; decision tools generate the candidates for their own kind of
  choice.
- The model service prepares current odds in the background. One pool plays
  numbered ranges of seasons or blocks of one NFL game. A large urgent
  decision can use every available core. Other seasons at the same priority
  can run together. A manual run joins the same queue and can help run short
  slices. Work is identified
  by the question, effective inputs, model version, seed, and counts needed
  for the requested detail. A past state stays pinned. A newer state of the
  same question takes precedence over further draws on the previous state.
  The last complete answer is separate while the new answer is pending.
- One strict order covers everything on that queue: a requested run that
  someone is waiting on or that is due within 15 minutes, the live week until
  its newest state has an answer, other requested runs, the background season
  odds, then further runs of the live week (ADR 0175). The background odds wait
  while live updates keep the runner busy. A state of the live week is dropped
  as soon as a newer one arrives, however far it got.
- A future completion notice will wake the agent when a job finishes.
  Questions registered ahead will be computed just in time, due before the real
  deadline by what has to follow: the agent's action and any approval.

## Missing projections and availability

- No projection means 0. ESPN removes the projection for byes, for players out,
  on IR or suspended, and for future weeks it expects a player to miss.
- A defense keeps a positive projection in its bye week, so byes are zeroed from
  the NFL schedule rather than read from the projection.
- A player whose availability is still uncertain is two branches, plays or sits,
  whether ESPN projects him or has withdrawn the figure (it does so for some
  doubtful players). The plays branch uses ESPN's projection, or where ESPN
  withdrew it, ESPN's figure from before it did. The matchup page's odds use the
  line the game is drawn from instead, which leaves such a player out of the
  lineup (ADR 0169). The chance he plays comes from
  his designation and the injury report.
- Each team's week is drawn 200 times over who plays, its manager starting the
  best lineup from them, and the mean and spread of those draws are the team's
  score. Weeks are drawn apart, so an absence that would carry from one week
  into the next is in each week's chance but not in the draws.
- The output lists every player valued at 0 for lack of a projection and every
  player being branched.
- Availability is one figure for the whole project: the chance a player plays
  each week, kept apart from his projection. Wherever a lineup is picked he
  plays or sits, drawn from that chance, with the bench behind him. The two are
  multiplied only to value one player over his remaining weeks, for the
  managers' pickups and the agent's simple method.
- ADR 0113 records that a projection ESPN does not publish is zero, here and
  everywhere else.

## Scores

- Each NFL game is drawn as a unit: both teams' box scores together (drives,
  plays, the pass and run split, yards, touchdowns, field goals, and
  turnovers), linked across the two sides, then shared out to the players by
  their projected targets and carries and scored by the league's rules. A
  defense scores from what the opposing offense did, and a kicker from his
  team's field goals and extra points. Teammates and opponents move together
  because they share a box score rather than through a table of pairs, and the
  stat lines it produces are what moving projections and games in progress
  need.
- Each run gets one outcome per NFL game. A batch can contain different
  inputs for different runs. Repeating one game's inputs across runs gives
  its standalone forecast.
- ESPN's projected stats are inputs to the game model. It can repair
  incompatible inputs and learn departures from those projections where
  they improve predictions of recorded stats on held-out seasons. Check
  distributions, including how teammates and opponents move together, and
  enforce the accounting identities on every outcome. Fantasy scoring follows
  the draw and never changes its results. This latitude applies only to game
  model experiments and the matchup page's odds (ADR 0169). Adopting a calibrated forecast in the installed model
  would require amending the projection rule when that change ships. See
  the [first experiment](research/nfl-game-draw.md).
- The baseline to beat is each player drawn on his own around ESPN's
  projection, linked to the others in his game by measured correlations.

The [play-by-play candidate](../tools/espn-projection-model/README.md#snapspy) simulates each snap from kickoff, a live regulation down, or a pending try or kickoff. A live game's starting point is read from the recorder's history (ADR 0168). For the matchup page, injury and return reports change which players can take the remaining snaps (ADR 0183). If a back, wide receiver, or tight end is unavailable, another player at his position takes his simulated carries and targets, including an unlisted replacement where needed (ADR 0184). Recent dropbacks inform who will pass, and a gap in carries or targets can lower a player’s remaining work even without an injury report (ADR 0185). While a quarterback plays in relief, the offense uses passing rates fitted on earlier replacements, and the backup gets a share of designed runs (ADR 0186). The active quarterback gets every scramble. His projected carries and yards per carry inform how often he scrambles and how far he gets, using an earlier starter projection for an identified backup when available (ADR 0190). On designed runs the gain affects the chance of a fumble. A fumble for no gain often goes to the quarterback, as do gains of one or two yards with a yard to go (ADR 0191). For tight ends and reserve quarterbacks projected to run without passing, earlier carries with the same club, the down, and proximity to the goal line help decide how often to give them the ball with a yard to go (ADR 0187). With a yard to go on third or fourth down or at the goal line, the club’s earlier runs help decide whether the starting quarterback keeps the ball (ADR 0188). With two or three yards to go, the starter keeps fewer runs on first and second down, especially away from the goal line, and more on third and fourth down (ADR 0189). The candidate is the default in the season benchmark, and the matchup page's live odds draw from it (ADR 0167, ADR 0169). Joint remains the replay comparison. Neither changes the agent’s installed odds.

The [experimental season simulation](../experiments/README.md) draws the supplied NFL schedule independently of the fantasy league. It retains player stat lines and absences, scores them once per set of league rules, and replays later lineup choices on the same outcomes. A changed snapshot can replace one game while other games keep their draws. ADR 0159 and ADR 0160 describe the experiment.

### From the experiment to installed odds

- Start with pregame forecasts through the final whistle, including tries
  and overtime. Build both NFL rosters from the same recorded cutoff,
  including unrostered players for every week. A lineup change can then
  reuse the draws even for a player the search adds later. Keep a player's
  chance of playing separate from his projected stats if he plays.
- The model is fitted offline, and the engine package ships the result: the
  fitted parameters and the indexed historical plays the draw samples.
  Evaluation and the host run the same prediction code, and the game model's
  version covers the code, the compiled simulator, and the data (ADR 0164,
  ADR 0167). Only the matchup page's odds draw from it so far (ADR 0169).
- Count recorded stats once. Keep the individual plays' credits for bonuses
  such as a long touchdown. Derive game yardage bonuses and defensive bands
  from final totals. Check every category the league scores, including
  position overrides. A category the draw cannot produce can look just like
  a real zero. Check known box scores against independent ESPN results before
  comparing forecasts.
- Compare distributions on the same games with inputs frozen before kickoff.
  Check individual stats, tails, and teammate and opponent dependence first,
  then league scoring, matchup margins, and win probabilities. Measure how
  quickly a real comparison can finish on the target hardware. Review that
  evidence before changing the installed forecast.
- Keep a comparison on one method. If a required game, scoring rule, or
  override cannot be represented, use the existing season calculation for
  the whole comparison where it can answer, and identify why. That includes
  games in progress until the live continuation is ready.

## The week and the world

- A simulated week runs on a clock of events: kickoffs and the locks they set,
  the nightly runs (waivers, standings, the waiver order), the weekly turnover,
  practice reports and the inactive list, and trades processing. Each mechanic
  follows the league's settings and the rules observed in
  `knowledge/espn-mechanics/`, and managers act at the moments real ones can.
- A live forecast starts with what has happened in every game so far. At a
  later simulated kickoff, managers can see results of games that have ended.
  A game still in progress keeps its final result hidden. We draw each game
  as a unit, so managers get no simulated play updates along the way.
- Everything from outside the league comes in three parts: what really
  happens, which nobody sees; what managers can see of it, and when; and how
  ESPN's figures react. Past data sizes all three, and the check is that what
  managers see is exactly as informative in the simulation as in the data: a
  questionable player sits as often as measured, and a player's past misses
  predict nothing beyond his updated projection.
- Injuries happen in games and between them. In a game, the chance rises with
  how much a player plays, and his share passes to his teammates for the rest
  of it; a missing player's share is split among his teammates as past seasons
  show. Between games (practice, illness), an injury lands on the week's clock,
  and when it lands decides what managers can still do about it.
- Projections move inside each run. ESPN's own update rule runs on each
  simulated game's stat lines. Each player has a real level his results come
  from, as likely above his projection as below, with a lasting part, a drift,
  and jumps from events such as a role change, and ESPN's figure chases it. The
  part of ESPN's updates the rule does not explain is drawn, and tied to the
  real level if the data shows it predicts later results.

## Behavior

Behavior is a setting on one engine, with two values, optimal and behavioral,
and both outputs are shown and compared. The behavioral one leads in the end,
for decisions above all; the optimal one is the position's "objective" state.
Our own team is always optimal. The optimal model is made realistic first, and
the behavioral setting is built last.

- **Optimal:** every team plays by our projections, through fast rules.
  - Lineups: the best projected legal lineup, injured and bye-week starters
    replaced from the bench.
  - Pickups and drops: claims filed and the waiver run played by the league's
    rules, then free agents raced for. A player is valued by his margin over
    the starting line in each remaining week that counts for the team, times
    his chance to play, discounted for how far projections can move by then.
    A week that cannot matter to the team, such as its playoff bye, counts
    nothing. The same valuation is the agent's simple method. Where the model's
    own comparisons keep preferring something the rule does not, such as
    holding a player near the starting line, the rule gains that term.
  - Injured reserve: an injured player moves into the slot to free a roster
    spot, and comes out before his kickoff.
  - Eliminated teams keep playing for the consolation ladder.
  - Blocking pickups, claiming a free agent an opponent needs, come later and
    in the playoffs only, where a bench spot has little future value.
- **Behavioral:** each manager follows measured habits, shrunk toward a league
  baseline while their own record is thin. Candidates: projected points left out
  of the lineup, out players started, response to a lost starter, willingness to
  claim a free agent who projects above a starter. By our projections these
  managers often choose worse lineups and moves. That is not always inattention
  or a lack of effort: some trust other sources or value players differently,
  and choose that way on purpose. Either way, a move that is better by our
  projections being available does not mean they take it. An eliminated manager
  may stop playing altogether.

## Win chance versus points

Maximum expected points is not maximum chance to win a matchup: an underdog
wants variance, yet points still count through the points-for tiebreaker and
seeding. Neither is weighed by hand. Our lineup is chosen by its title odds: a
few candidates (the points lineup, the lineup with the best chance in the
matchup, some between, and, where losing the matchup could help, the lineup
with the worst chance) are compared on shared draws. Each commits only the
choices due at the next lock unless more are explicitly fixed. Simulated
managers use the fast points rule for the remaining choices. Before changing
that rule, measure how often the margin known at a later kickoff changes the
preferred lineup, how much that affects matchup and title odds, and what it
costs to revisit those choices.
Telling safer and riskier lineups apart needs the correlation and spread work
first.

## During games

Keep the stats already recorded and draw the remaining stats jointly. Condition
on the current possession, field position, clock, score, down, distance,
timeouts, and what the game so far tells us about who is playing and how they
are used. Check forecasts at successive points in a game as well as at kickoff.
The matchup and the estimates of later projection changes use the same outcome.

If several plays arrive together or while a forecast runs, account for all
of them and use the newest state for the next live odds or decision.
A play usually changes just one game's remaining draws this week. A fantasy
move alone changes none. Revisit the fantasy decisions that depend on what
changed. The season can continue from each matching run's football and league
state, even if it uses fewer runs than the live view. Later weeks can change
across the league as projections move.

## History

- Inputs are recorded when they change, stamped with the time, and the model can
  run as of any past time every input it needs was recorded by. A question about
  the past is an as-of time plus overrides.
- Each change in what a manager can know or do marks a moment. Two plays in
  one read give two moments, one projection update covering many players
  gives one, and a lineup lock gives one even without a new read. Use the
  event time where known and keep the first observation time too.
- Spare capacity fills in a full-season forecast with the latest model for
  every moment that can be reconstructed, including those skipped live.
  Cover recent gaps first, then refine estimates to a measured target. Keep
  totals and the runs they cover so more draws can improve an estimate
  without storing every simulated season.
- The odds computed for the league as it stands store their headline outputs
  with the as-of time and the model version, kept only where they differ from
  the run before, and never replaced. Recomputing answers what today's model says about
  a past moment; only a stored output answers what the model said then.
  Everything finer is recomputed on demand. The version is a digest of the
  model code and, for the joint draw, the fitted data it uses.
- Player data and league data are recorded directly, not rebuilt from
  transactions. Player data (every future week's projected stat lines, season
  and rest-of-season projections, injury status, NFL team, position and
  eligible slots, when ESPN last had news on him, whether he is on ESPN's
  undroppable list, ESPN's ownership across every league, and the NFL's
  official injury report with practice participation)
  needs no credentials.
  League data (rosters, each player's availability in the league, lineups,
  waiver order, offers to us, transactions, standings, schedule, settings, and
  ESPN's own season simulation) does. Each open-air game's weather forecast
  needs none, and is kept to measure what weather does to scoring. Every
  game's plays need none either. A play enters the timeline at its own wall
  clock even if first seen late. A correction or removal is a separate event
  dated by the first read that shows it. Prefer ESPN's publication time if
  it can be established. The time ESPN last republished the whole play list
  cannot by itself date a particular edit. The injury report
  is the evidence for whether a questionable player plays. ESPN's simulation
  is an independent check on our odds.
- The recorder keeps every attempt each source makes and each value a source
  gives where it changed, exactly as given, in one history for every source,
  with no derived figures such as points. Each source reads on its own and
  fails on its own.
- Each player-week projection carries its source: ESPN, an estimate of ESPN's
  pending update, an estimate of a promotion, or an override. Estimates are a
  setting, on by default, and the output lists which players are estimated.
- A check of the whole model builds up from seasons recorded this way. Past
  seasons hold each week's projection only as it stood at kickoff, so they
  check the pieces (scores, how kickoff projections move, availability) but
  cannot replay a season honestly: a run as of an early week would see later
  weeks' projections that already knew what that week did not.

## What the agent is told

The agent reads a short description of the model every turn, beside the
strategy: `knowledge/season-model.md`. It is kept by hand, and a change to
anything it describes changes it in the same pull request.

- It has an entry for each decision a manager makes in a season (the lineup;
  claims, adds and drops; injured reserve moves; trades, votes included),
  saying how the model's managers make it in each behavior setting and what
  they take into account, and one for each thing nobody decides: each player's
  projection and how it moves, whether he plays, how a week scores, games in
  progress included, and how the standings, seeds and bracket settle. Beside
  those it says what the model starts from and what its numbers mean. Fantasy
  football fixes both lists, so a feature edits an entry, and a line is added
  only for something no entry mentions yet.
- A line says what the model does where the agent would otherwise assume
  something else. Something the model does not do is named only where it is
  big, such as the pickups and trades nobody makes. How a rule is computed, its
  constants and the evidence for it stay here and in the code, and a manager's
  measured habits reach the agent in the model's output.
- It describes the model as it is on `main`, in the present tense and with
  nothing planned, one line per paragraph and citing nothing.
- It stays under about 4,000 characters. A change that would take it past
  that rewrites the entries it touches rather than raising the figure.

## Open

- **Trades between other teams.** Without them, a good player stuck behind
  better ones on his roster is worth nothing to the model, though he is trade
  currency. With every team valuing players by the same projections, the only
  trades both sides like are the ones roster construction makes, and a rule
  could find swaps that raise both teams' starting points. Held until waivers
  and moving projections exist: it is the costliest behavior to simulate, and
  making every trade both sides like would make the optimal league far busier
  than a real one.
- **Fitting the rules to the model.** An option that pays off through a later
  decision is valued only as well as the rules make that decision. Fitting the
  rules to the model's own choices and running again with the better rules is
  the general way to widen what the model can value; it comes after the work
  on the model's fidelity.
- **The draft** is the model's fourth stage, due before the 2027 draft. How the
  model reaches it is not decided yet, and takes a decision record of its own.
