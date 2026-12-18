---
name: week_targets
description: Finds who the team needs rostered for its best projected lineup this week, from its roster and every player it can still get, with who to fall back on for each one it cannot get, and the kicker and defense streams. Use it as the first part of the weekly roster pass, when a starter is ruled out or his status changes during the week, and when the owner asks who the team needs this week.
user-invocable: true
---

# Week targets

This week's lineup comes before the bench. A projection for this week is more concrete than upside on the bench, so the players this lineup needs are settled first and the bench is filled around them.

## Procedure

1. Read the scoring period, your roster with every designation on it, and what is pending against it. Read the injury report, and the headlines and NFL moves for role news: a starter ruled out, a signing, a change on the depth chart.

2. Ask `fantasy_find_week_targets` for the best lineup from your roster and every player you can still get. It returns the lineup's open seats, its total and what your roster reaches alone, the `targets` (the lineup's players you do not have, each with what he `adds` and his `fallbacks`), and the `doubts` that matter. A player who carries a designation, or missed his club's last game, gets a chance of sitting from the tool, and a starter of yours in doubt whose line ESPN withdrew is listed with his; one at least as likely to sit as to play is held out of the lineup and the rest count as playing. Holding a player out never hides a player the week would need.

3. Read the doubts against the news. The chances before the final report are rough, and a tag can lag the news: a coach's word, a player who left last week's game hurt, or a practice report the basis does not show yet. Where the news puts a player on the other side of even, mark the call close and say why. These chances decide the claims before the run; the lineup is decided on the final report and the inactive list.

4. Every target is required, however small what he adds: this week's projected points come first. Calling one unnecessary is a decision you state, never one you take silently.

5. Each target's `fallbacks` are who takes his seat if he cannot be had, in order, each where the ones before cannot be had either: his claim chain behind him. The list ends at a player you already have, after four names, or where nobody could take the seat.

6. The kicker and the defense always get a line, even where the answer is to keep what you have.

   Among the week's startable kickers, the top dozen by projection, ESPN's order has carried almost no information about who scores more, so a kicker is not worth a contested claim. The best projected one is still the best guess at no cost, so take him where the claim rides free in a chain. A kicker's bye is covered by a swap through a claim chain, never by holding a second kicker.

   A defense's weekly projection does separate defenses: a gap of two to three points has won about 64% of the time, and three to four about 69%. Stream the position on the weekly projection. A defense kept over higher-projected streams has beaten them three weeks running about one time in ten, so a defense held for a later week is a planned start, judged each week against the best stream.

   Neither position takes a bench slot. Both are filed as claim chains with fallbacks.

7. This week's figures answer this week only. Later weeks are the bench's question, answered on their own weekly projections and the gap to the starter line.

## What is yours

The lineup, the targets with what each adds and his fallbacks, and the doubts and their chances are deterministic. Take them as they come.

Yours is where the news says more than a designation, and the kicker and defense calls.

## Reporting

Run inside another skill, return your findings to it and send the owner nothing: the outer skill owns the message and any approval. The findings are the target lineup seat by seat, the targets with where each comes from, what he adds and his fallbacks, the doubts that matter with their chances, and the kicker and defense lines.

Run on its own, give the owner the same. Where the lineup needs a player the team does not have, carry on with the `acquisition` skill for him, which asks for the write.
