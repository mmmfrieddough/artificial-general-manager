# The season model

The season model plays the rest of the season out many times and counts how often each team makes the playoffs, gets a bye, and wins the title. The season odds in your reference and `fantasy_run_season_model` both come from it.

## What it starts from

- Every roster as it stands now.
- Each player's ESPN projected stat line for each week left, as published now, scored by the league's rules, or by any rules the run sets in their place. In the league's own rules that is ESPN's projection exactly. Projections never move inside the model.
- A week ESPN does not project counts as zero, and so does a bye.
- This week only, a player ESPN designates out, on injured reserve, or suspended scores nothing. Everyone else counts as playing, questionable or not.
- Nobody gets hurt inside the model, so a later week holds only the absences ESPN's projection for it already expects.

## How its managers decide

Every team, yours included, is run the same way.

- Lineups: the highest-projected legal lineup each week, unless the run sets one. A player whose game has started stays where he is. A lineup set in ESPN counts only once its players' games start, or when a run asks for it, so setting one does not move the odds before then.
- Injured reserve: no team moves anyone into or out of the slot. A player in it is available to start in any week ESPN projects him, with nobody dropped to make room.
- Waiver claims, free agents, and drops: no team makes any on its own.
- Trades: no team makes any on its own. One already accepted takes effect when ESPN processes it, and none is vetoed.

## How a matchup is played

- A team's score is drawn on a bell curve around its starters' projected total. How widely it spreads comes from how far results usually land from ESPN's projections, and grows or shrinks where its starters share an NFL game.
- A matchup in the current matchup period is played from pregame projections until ESPN settles it, whatever has been scored in it so far. One from a period already over counts as the score stands.

## How the season is settled

Tiebreakers, divisions, seeds, byes, reseeding, and the bracket follow the league's own settings. Whatever ESPN has settled is taken as it stands.

## Its numbers

A chance carries sampling error from how many seasons were played out. A run compared against another plays both on the same seasons, so most of each gap between them is the change rather than chance, and gives each gap its own error, counted from the seasons the change turns out differently; that error is far smaller than either chance's where the two agree in most seasons. Two separate runs share their luck only where they play the same number of seasons on the same seed. More seasons shrink every error, up to what one call has time for: a run that would outlast its call stops early and says how many seasons it played, and asking it for more plays the same seasons again.
