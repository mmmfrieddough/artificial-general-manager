# ADR 0199: Where a starting quarterback in doubt sits, his backup has the passes

**Status:** Accepted. Amends ADR 0198
**Date:** January 1, 2027

## Context

Until ESPN rules on a starting quarterback it projects him in full and his backup for next to nothing. A game drawn from those lines played his offense as well without him as with him. Where he sat, his backup, his runners, and the defense facing him were all counted wrong.

## Decision

Until the game kicks off, and only while a starter is in doubt for it, the runs where he sits are drawn from his club's lines with his backup in his place. His backup's line is the estimate of ESPN's promotion that the projections tool already gives. Where the backup started the club's last game, it is the line ESPN gave him for that one.

His teammates' lines stay as they are. In ESPN's own rulings a top receiver's projection moves by about half a point, and scaling receivers and runners to the backup's totals came no closer than leaving them alone. The game model takes an offense's strength from its passer and its totals, so teammates still score less where the backup is worse.

The backup is the quarterback ESPN projects for most, and where it projects none, one who is not hurt, then the most owned. Most backups did not play in their club's last game, which elsewhere all but rules a player out of the next. Here it says nothing, so a healthy backup has a healthy player's chance.

In doubt means listed: on ESPN's tags or the club's final report. A healthy starter also has a small chance of sitting, about 1 in 40, which is left as it was. Covering it would draw nearly every game up to four ways for a difference too small to see.

## Consequences

- On 8 rulings recorded in the week of the game, the simulated points of the backup came within about 1 point of what ESPN's own lines gave after the ruling, where before he could get none. The average miss halved for the club's runners and fell by three quarters for the defense facing them.
- Where neither the starter nor the backup started the club's last game, there is no estimate, and the game is drawn as before.
- The estimate leaves out the backup's own seasons before this one, which would take a read of ESPN.
