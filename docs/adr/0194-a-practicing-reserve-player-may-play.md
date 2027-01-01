# ADR 0194: A player practicing on injured reserve may play this week

**Status:** Accepted. Amends ADR 0154
**Date:** December 31, 2026

## Context

ADR 0154 made this week's game certain to be missed by any player on a reserve list. ESPN keeps a player's injured reserve tag until his club activates him, most often the afternoon before the game. Until then every tool left him out of a game he was more likely than not to play.

A club can have a player on injured reserve practice for three weeks before it has to decide on him, and it lists him on its injury report while he does. That separates him from the rest of the list. Of the players ESPN had on injured reserve in weeks 4 to 16 of 2026, all 642 whose clubs did not list them that week sat, and 10 of the 46 listed as Questionable did (`docs/research/nfl-designation-sit-rates.md` §15).

## Decision

**This week's game is no longer certain for a player on injured reserve whose club has him practicing, or gives him a status short of Out.** His chance of sitting is measured from his club's report. ESPN's tag says only that he is not activated yet.

- Anyone else on injured reserve is still certain to sit, as is a suspended player.
- Clubs must activate a player by a set time. One still on injured reserve an hour after it has almost no chance of playing.
- A player who may play this week has no games left to serve, and his season is not over, whatever the tag's date or ESPN's return date suggests.

## Consequences

- The live odds, the season model, the week targets, and the NFL game model count such a player for the chance he plays, days before ESPN changes his tag.
- Week targets can start a player ESPN still shows on injured reserve, and name him as a doubt.
- The rates rest on small counts, 88 players at the final report. They are worth measuring again after another season.
