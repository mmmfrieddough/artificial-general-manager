# The season model

The season model plays the rest of the season out many times and counts how often each team makes the playoffs, gets a bye, and wins the title. The season odds in your reference and `fantasy_run_season_model` both come from it.

## What it starts from

- Every roster as it stands now.
- Each player's ESPN projected stat line for each week left, as published now, scored by the league's rules, or by any rules the run sets in their place. In the league's own rules that is ESPN's projection exactly. Projections never move inside the model.
- A week ESPN does not project counts as zero, and so does a bye. For a player ESPN lists as hurt, a week it stopped projecting counts at what it projected before.
- Every player has a chance of missing each game, which the `players` detail shows as `sit_chance`. This week's comes from ESPN's tag, the practice reports, and the inactive lists. A later week's comes from his status and how many games he has missed, so an absence fades week by week. A healthy player's is small and grows the further off the game is. A player on injured reserve cannot return before he is allowed to, and one already practicing may play this week, even while ESPN still lists him there, until the deadline to activate him passes.
- Each week is drawn on its own: a player who sits one week is no likelier to sit the next than his chance already says.

## How its managers decide

Every team, yours included, is run the same way.

- Lineups: the highest-projected legal lineup from whoever turns out to play, so the bench covers a starter who sits, unless the run sets one. A player whose game has started stays where he is. A lineup set in ESPN counts only once its players' games start, or when a run asks for it, so setting one does not move the odds before then.
- Injured reserve: no team moves anyone into or out of the slot. A player in it is available to start in any week ESPN projects him, with nobody dropped to make room.
- Waiver claims, free agents, and drops: no team makes any on its own.
- Trades: no team makes any on its own. One already accepted takes effect when ESPN processes it, and none is vetoed.

## How a matchup is played

- For the installed season odds, a team's score is drawn on a bell curve around what its lineup is projected for, averaged over who plays. Its spread is ESPN's usual miss, and allows for starters who share an NFL game. Opposing teams are drawn apart.
- `fantasy_search_lineup` and `fantasy_calculate_win_chance` play this week's NFL games out instead, so their chance for this week's matchup can differ. Teams there set lineups at each kickoff by expected points, knowing who plays in them and only the chance of it later. Where a roster has a place, a free agent can cover a player who sits or may. Nobody claims on waivers or upgrades.
- In those games, a back, receiver, or tight end Questionable on the final injury report without a full last practice has about a one in five chance of a limited role if he plays, which ESPN's projection leaves out. No one else is marked down for an injury, not even in his first game back.
- A matchup in the current matchup period is played from pregame projections until ESPN settles it, whatever has been scored in it so far. One from a period already over counts as the score stands.

## How the season is settled

Tiebreakers, divisions, seeds, byes, reseeding, and the bracket follow the league's own settings. Whatever ESPN has settled is taken as it stands.

## Its numbers

A chance carries sampling error from how many seasons were played out. A run compared against another plays both on the same seasons, so most of each gap between them is the change rather than chance, and gives each gap its own error, counted from the seasons the change turns out differently; that error is far smaller than either chance's where the two agree in most seasons. A higher target adds seasons to a matching run. The reference and your calls share work on the same inputs, settings, and model version. At the same seed and run count, splitting the work across more cores gives the same result. Check the actual count and error. A call can return before the target is met. If work continues, ask again for the same comparison. Zero draws means there is no estimate yet. A previous or superseded result belongs to older inputs. You can refresh and record the league, matchups, projections, and NFL schedule before a decision. A run on a named past time stays at that time.
