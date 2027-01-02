# The NFL game model

Simulates one NFL game, from the moment before kickoff to the final whistle or from any moment in between, as many times as a question needs. Every run is a whole game, with its plays, its score, and a stat line for each player.

This says what the model is and what it is held to. [Not there yet](#not-there-yet) lists where the code still falls short.

## What it is for

- **Stat lines as uneven as real ones.** A player's results are lopsided, and how far they spread depends on his role and the game around him. Playing the game out gives that shape, which a bell curve around his projection cannot.
- **Players who share a game.** A touchdown pass counts for the passer, for the receiver, and against the defense, because all three are in the same simulated play. No table says who moves with whom.
- **Games in progress.** The clock, the score, and the ball decide what can still happen, and this is where playing the game out gains the most. Before kickoff the gain over a bell curve is small. The same model is used there too, so that there is only one.

Its main use is as a part of the season model, which plays a fantasy league on the games simulated here.

## One snapshot in, one result out

The snapshot holds everything known at one moment:

1. **The game:** the clubs, the season and week, and where it is played.
2. **The players:** both teams, each player with his projection for this game and whether he is active.
3. **Where it stands:** about to kick off, or the clock, the score, the ball, and what comes next.
4. **What has happened:** each player's stats, the plays, the injuries, and the clubs' earlier games this season.

Each run gives the final score and every player's final line. One snapshot, seed, and run number always give the same game, however the runs are split up.

## What belongs here

- **Facts come in, and interpretation stays inside.** The caller says what is true. What is worked out only because this model wants it, such as how often a club's quarterback keeps the ball with a yard to go, is worked out here, by the same code for a live game and for a test on past ones. If swapping in another model would force the caller to change, the piece belongs in the model.
- **It starts the moment before kickoff, with who plays already settled.** The snapshot says who is active and what everyone is projected for with that lineup, whether that came from ESPN, from a simulated season, or from an estimate of ours. A chance that somebody sits is not an input. The caller settles it first, and simulates the game each way it can turn out. From kickoff on, the model decides who leaves and who steps in. These are different problems: a backup coming off the bench passes worse than he does as a starter.
- **Nothing here knows about fantasy.** No league, scoring rule, lineup, or fantasy point reaches the model. Players' projections and results are stats, so one set of games serves every league and every question.
- **Nothing here reads anything.** The model uses no network and no database, and does not know which source a fact came from.

## What it is held to

- **Every number is fitted.** A script works it out from data, so the model can be rebuilt and a season added. Public archives come first, since anyone can download them. Our own recorded data is used where it holds something they do not, such as how ESPN moves a missing player's work to his teammates, and what a script needs of it is kept so that the fit can be repeated. Only the rules of football are written in by hand.
- **Every part has a reason to be there.** It improves the forecasts on seasons it was not fitted on, or it is plainly how football works and does them no harm. A real effect can be too small to show above the noise, so finding no gain does not rule a part out, while a clear loss does. Parts that only make sense together are judged together.
- **Every run adds up.** A completion has a passer and a receiver with the same yards, and both teams' lines describe one game.
- **Results are simulated, never adjusted.** When what goes into a game changes, the game is simulated again. A kept run is used as it was or not at all, and never scaled or edited to fit. Adjusting one is a last resort, for something that cannot be done any other way.
- **It can be opened up.** What went in can be read and changed, one game can be simulated on its own, and the results can be read down to each player's line in a single run. Each part that moves a player away from his projection, such as his use so far, can be switched off, and simulating the same game without it shows what it did. The fitted numbers cannot be set.
- **It is fast.** A question takes thousands of runs, so the plays are simulated in compiled code and credited to players in arrays.

## How it works

1. Both clubs' projections, set against past games, say what this game should average.
2. The simulator plays each snap from where the game stands: the call, the gain, the clock, kicks, tries, and overtime, given the down, the field, the score, and the timeouts left. A passer who replaces the starter plays at rates fitted on earlier replacements. Near its own goal line an offense runs more, takes fewer sacks, completes fewer passes, and keeps most losses out of the end zone. A safety follows from where the play ends, or from a penalty in the end zone.
3. Kicks are plays too, and one rule covers everything run back: a kickoff, a punt, an interception, or a lost fumble. The ball is taken at a spot, the yards are drawn from how far real ones go, and it is a touchdown if they reach the goal line. Otherwise the next drive starts there. How far depends on a throw's depth, on whether a fumble came on a sack, on how far a punt was kicked, and on where a kickoff was caught. Any kicker's field goals and extra points can be blocked, at a chance set by the distance, and so can a punt.
4. It plays two games for every run asked for and chooses among them by weight, so that the average comes out as intended without breaking up any game's sequence of plays.
5. Each play is credited to players by their projections, their use so far, and who is available. A missing back's, receiver's, or tight end's work goes to others at his position. Each of them can also be hurt in the simulated game, mostly on his own carry or target, and misses a few snaps or the rest of it. His share while he plays is raised to match, so that injuries widen his results without lowering his average. One who was Questionable on the final injury report and did not practice in full sometimes plays a limited role, from most of his usual snaps down to almost none, and teammates take what he leaves. ESPN does not allow for that, so it does lower his average. His work so far in a live game says which role he is in. Scrambles go to the passer, and a club's earlier short-yardage runs help decide who carries with a yard to go. ESPN's projected return touchdowns say who returns a kick, not how often a club scores on one: over eight seasons they did not tell clubs apart.

## Not there yet

- Part of where the game stands is passed beside the snapshot, and a player's chance of sitting is still applied while runs are drawn instead of being settled first.
- The caller works out some of what belongs inside, such as short-yardage habits and a backup's earlier projections.
- A run gives the rest of the game, to be added to what is already recorded, and its final score comes from a separate call.
- Bonuses for long touchdowns are missing.
- No part can be switched off by itself, and nothing the agent can call reaches the model.
- The scripts behind the fitted data are not in the repository, and some numbers in the code have none.

The [evaluation suite](../../../../../tools/espn-projection-model/README.md#snapspy) has the commands that test the model on past games.
