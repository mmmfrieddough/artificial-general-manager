---
name: projection_changes
description: Explain a postgame projection update, whether ESPN has published it, we predict it, or some changes have landed and others are still expected.
user-invocable: false
---

# Explaining a projection change

Compare the same future week throughout. Keep it distinct from the game that supplied the evidence. For a general question start with his next game and check another later week to see whether the change extends beyond one matchup.

1. Read the completed game's result and the future weeks with `espn_get_player_stats`. For workload, `include_team` gives the club totals. Look at teammates too when a change of role is plausible.
2. Read `espn_get_projection_history` with `stats` set to "all" or the categories in question. For what ESPN expected in the completed game, use the last line recorded by kickoff for that week. ESPN can rewrite its stored line later. For the future weeks, set `since` to the final whistle to include the preceding baseline. A poll dates when a change was first seen. Flag gaps or a missing baseline. A withdrawn line differs from a forecast of zero touches.
3. For a past interval use the recorded values and points through its end. The history holds ESPN's lines only. For a current comparison read `projected` (ESPN now), `predicted` (where we expect it to land), and the corresponding league points from `espn_get_projections`. Check freshness for each week and name any opponent the estimate excludes.

Explain the part the owner asked about. For a published change give the before and after. For a pending change compare ESPN's line at `prediction_as_of` with our predicted line. For a mix show the baseline, what ESPN has changed, and the further change we expect. The prediction is the resulting line, so never add it to the published one. If a newer ESPN revision has overtaken the prediction, flag that timing and avoid treating the difference as a further move. If no prediction is available, say what is known.

Use the same evidence for either change. Separate opportunity from efficiency. More carries can mean a bigger share of the rushing work or more rushing by the whole team. Compare carries and targets with the club's totals on the same basis. For rates compare rushing yards per carry, receptions per target, and yards per catch where the denominators exist. Set the player's result against what ESPN expected for that game. Do not add scoring bonuses or yardage thresholds to the underlying counts, or count a passing touchdown as one the passer scored himself.

ESPN often updates workloads first and rates later. Our estimate models the steps still to come. A similar shift across later weeks suggests a change in role or team expectations. One opponent can move a single week. ESPN also revises defenses and touchdown rates across the league, and a teammate's availability may move a projection independently of the game. Distinguish what the numbers show from a possible explanation. Never adjust the forecast yourself.
