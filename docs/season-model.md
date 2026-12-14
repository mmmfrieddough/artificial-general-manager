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
  worth the change in odds it produces.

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
  the same outputs. A call cut short by its time limit plays as many seasons as
  the machine manages, so only that count is not fixed.
- Moves are compared on shared draws, so the difference between two outputs is
  the move and not luck.
- Matchup chances are an input kept separate from the standings logic.
- The matchup win chance the agent reads comes from the model's matchup step,
  with the lineups as set fed in, so a refinement to how matchups are played
  reaches both.
- No simulated trades for other teams; proposals between other teams are not
  visible anyway. Whether our offers are accepted is judged by the agent, not
  modeled. An offer made to us is an open choice like any other, since we can
  accept it at any time: the position value already includes accepting it if
  that helps, and the odds drop only if it is withdrawn first.
- An accepted trade takes effect when ESPN processes it: the acceptance time
  plus the league's review hours, pushed to the end of the scoring period when
  that would outlast a traded player's kickoff. Until then the old rosters play.
  No veto is counted unless one is set: the model measures no manager's
  behavior yet, and estimating a chance of one waits for the realistic setting.
- Generic over league settings: playoff teams, byes, tiebreakers, divisions and
  the rest come from each league's settings, and nothing is sized for one
  league. An option that takes real work and would probably go unused is
  decided case by case; bidding waivers are out of scope.
- Whatever the model takes on unchecked gets an issue in the milestone when it
  is introduced: a figure from earlier research, a placeholder, or a
  simplification. Earlier research often came from quick sessions whose results
  nothing depended on, so each figure is verified before the model's answers
  rest on it.

## Missing projections and availability

- No projection means 0. ESPN removes the projection for byes, for players out,
  on IR or suspended, and for future weeks it expects a player to miss.
- A defense keeps a positive projection in its bye week, so byes are zeroed from
  the NFL schedule rather than read from the projection.
- A player whose availability is still uncertain is two branches, plays or sits,
  whether ESPN projects him or has withdrawn the figure (it does so for some
  doubtful players). The plays branch uses ESPN's projection, or where ESPN
  withdrew it, ESPN's figure from before it did. The chance he plays comes from
  his designation and the injury report.
- The output lists every player valued at 0 for lack of a projection and every
  player being branched.
- ADR 0113 records that a projection ESPN does not publish is zero, here and
  everywhere else.

## Behavior

Behavior is a setting on one engine, and both outputs are shown and compared.
The realistic one is the main one, for decisions and predictions alike. Our own
team is always optimal.

- **Optimal:** every team plays by our projections. Best projected legal lineup,
  injured and bye-week starters replaced from the bench, waivers claimed under
  the league's priority rules with a greedy rest-of-season roster rule.
- **Realistic:** each manager follows measured habits, shrunk toward a league
  baseline while their own record is thin. Candidates: projected points left out
  of the lineup, out players started, response to a lost starter, willingness to
  claim a free agent who projects above a starter. By our projections these
  managers often choose worse lineups and moves. That is not always inattention
  or a lack of effort: some trust other sources or value players differently,
  and choose that way on purpose. Either way, a move that is better by our
  projections being available does not mean they take it.

## Win chance versus points

Maximum expected points is not maximum chance to win a matchup: an underdog
wants variance, yet points still count through the points-for tiebreaker and
seeding. Neither is weighed by hand. Our lineup is chosen by its title odds: a
few candidates (the points lineup, the lineup with the best chance in the
matchup, and some between) are each fixed for the week and compared on shared
draws, while every lineup inside the simulation comes from the fast points
rule, so nothing recurses. A candidate beating the points lineup is evidence
for improving the fast rule. Telling safer and riskier lineups apart needs the
correlation and spread work first.

## During games

Results stay accurate while games are being played, predicted from the state of
each game so far. Both the method and the form of its output are open, and
worth experimenting with. The output is probably underlying stats such as
targets and carries rather than a points total, since more sophisticated
estimates of how ESPN will move a player's later weeks could use those too, and
it may also carry something about variance. That week's matchup and that
estimate both draw on it. One player's remaining score is lopsided, usually
under his projection and occasionally far over, so a normal curve misjudges a
matchup late in the week (`docs/research/espn-projection-accuracy.md`).

## History

- Inputs are recorded when they change, stamped with the time, and the model can
  run as of any past time. A question about the past is an as-of time plus
  overrides.
- Every run stores its headline outputs with the as-of time and the model
  version. Recomputing answers what today's model says about a past moment; only
  a stored output answers what the model said then. Everything finer is
  recomputed on demand.
- Player data and league data are recorded directly, not rebuilt from
  transactions. Player data (every future week's projected stat lines, season
  and rest-of-season projections, injury status, NFL team, position and
  eligible slots, when ESPN last had news on him, ESPN's ownership across every
  league, and the NFL's official injury report with practice participation)
  needs no credentials.
  League data (rosters, each player's availability in the league, lineups,
  waiver order, offers to us, transactions, standings, schedule, settings, and
  ESPN's own season simulation) does. Each open-air game's weather forecast
  needs none, and is kept to measure what weather does to scoring. Every
  game's plays need none either: a play enters the timeline at its own wall
  clock, and a later correction to it when it was seen. The injury
  report is the evidence for whether a questionable player plays; ESPN's
  simulation is an independent check on our odds.
- The recorder keeps every attempt each source makes and each value a source
  gives where it changed, exactly as given, in one history for every source,
  with no derived figures such as points. Each source reads on its own and
  fails on its own.
- Each player-week projection carries its source: ESPN, an estimate of ESPN's
  pending update, an estimate of a promotion, or an override. Estimates are a
  setting, on by default, and the output lists which players are estimated.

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

- **New information.** Real pickups happen because the world changes, such as an
  injury making a backup valuable. With fixed projections, simulated waivers go
  inert after the first week.
