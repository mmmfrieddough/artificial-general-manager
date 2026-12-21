---
name: projection_changes
description: Explain how ESPN revised a player's projections after a game, which stats changed, and what might account for the change.
user-invocable: false
---

# Explaining a projection change

Keep the game that supplied the evidence separate from the week being forecast. Compare the same future week before and after the game. For a general question start with his next game and check another later week to see whether the change extends beyond one matchup.

1. Read the played week's pregame line and actuals alongside the future weeks with `espn_get_player_stats`. Check the game state. If it is still live, say what has happened so far. For workload, `include_team` gives the club totals. Look at teammates too when a change of role is plausible.
2. Read `espn_get_projection_history` for the future weeks with `stats` set to "all" or the categories in question. Set `since` just before kickoff to include the preceding baseline. Use the final whistle to separate in-game changes from later ones. Check for gaps, a missing baseline, and later events such as an injury or a change of starter. The dates are when a poll first saw each change. A line that disappeared is different from a forecast of zero touches.
3. Check each future week's freshness for an update still pending now. For an earlier window use the changes observed by its end. ESPN often updates a team's workload shares first and its rates later. A change elsewhere can arrive before either. If the update is pending or the record is incomplete, say what you can establish. Compare the last line before the game with the updated line, giving the weeks, the change in league points, and the stats behind it. A stat can move even when the points stay put.

Separate opportunity from efficiency. More carries can mean a bigger share of the rushing work or more rushing by the whole team. Compare carries and targets with the club's totals on the same basis. For rates compare rushing yards per carry, receptions per target, and yards per catch where the denominators exist. Use the player's actual game alongside what ESPN expected for that game. Do not add scoring bonuses or yardage thresholds to the underlying counts, or count a passing touchdown as one the passer scored himself.

A similar shift across later weeks suggests a change in role or team expectations. One opponent can move a single week. ESPN also revises defenses and touchdown rates across the league, and a teammate's availability may move a projection independently of the game. State what ESPN changed as fact and offer a reason only as an inference supported by the evidence. ESPN's published forecast stands.
