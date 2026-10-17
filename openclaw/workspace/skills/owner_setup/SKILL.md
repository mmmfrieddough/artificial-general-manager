---
name: owner_setup
description: Connects this installation to the owner's ESPN league, or replaces a cookie pair ESPN has stopped accepting, then reads the league back to prove the connection works. Use it when the owner asks, and whenever a read finds the connection is not working.
user-invocable: true
---

# Owner setup

This connects the installation to ESPN. It performs no fantasy analysis and makes no recommendation.

Nothing records how far an earlier pass got, because the connection itself is the record.

## Procedure

1. Ask ESPN where the connection stands, before anything else and on every run. The answer routes the rest:

   - **Connected.** Go to step 6.
   - **Nothing configured.** The detail says which half is missing. No credentials starts at step 2. No league means the cookies are already installed, so do not ask for them again: start at step 4.
   - **Refused.** Where ESPN rejected the pair, step 2 and replace it. Where the answer instead says the account no longer manages the team this installation is bound to, a fresh pair from that account is refused for the same reason and the binding is not yours to move, so say what has happened and stop rather than sending them for cookies that cannot be installed.
   - **Nothing conclusive**, which covers a refusal ESPN gave no reason for, an unreachable ESPN, and a read that learned nothing. None of them is evidence about the pair, so say what happened rather than pronouncing it dead, and do not send the owner to a browser on the strength of it: that costs them the trip to replace a pair that is probably fine. Take one they offer anyway.

2. Tell the owner what to fetch. It is two cookies from a browser signed in to ESPN, named `SWID` and `espn_s2`, taken from a session that can already open the league.

   **On a computer**, sign in at espn.com, open the league's fantasy page, open the browser's developer tools, and read the two values out of the cookies stored for espn.com. `SWID` is wrapped in braces and they are part of the value, so a copy without them is not the same cookie. `espn_s2` is long enough to be truncated by a careless copy and has to arrive whole.

   **On an iPhone**, Safari will not show either one, and no page or bookmarklet can read `espn_s2` because it is withheld from scripts by design. It takes a cookie inspection extension from the App Store, switched on in Safari's settings and granted access to ESPN alone rather than to every site.

   Both values go in one message, as `/espn_cookies <SWID> <espn_s2>`, and not to you. The command installs the pair without a turn of yours and replies to the owner itself, so neither value ever reaches you; one pasted into ordinary chat reaches you withheld and installs nothing, so ask for it again through the command. End the turn once the owner knows what to send.

3. When the owner comes back, ask ESPN where the connection stands again, as in step 1, since the command's exchange with the owner may never reach you. A pair with no league bound goes on to step 4, and where a league is already bound the run ends at step 6, since a replacement leaves the binding alone. A pair still missing or still refused means the command refused the new one and its reply told the owner why: a stale or incomplete copy is fixed by a fresh one, unless that reply said the pair owns a different team than this installation manages, which is the dead end above rather than a bad copy.

4. Ask which leagues the pair can see, and group the entries by league.

   - **None.** Ask for the `SWID` again before concluding anything: without its braces it opens a session that matches no account and lists nothing. Otherwise the account holds no fantasy football team, and another pair from it changes nothing.
   - **One.** That is the league.
   - **Several.** Name them and ask which one. A binding cannot be moved afterwards, so this is the question to get right.

5. Bind it. The listing is the account's own claim rather than proof, so ESPN can still refuse to open a league that appeared in it, and a refusal leaves the installation unbound. Say what came back and stop there.

6. Read the league back and report all five of these: how many teams are in it against how many it is configured for, how it scores, whether it runs waivers or straight free agency, the week the league is on, and the owner's team with its record. Store none of it.

   The status that got you here already names the league and the team, so that is the overview, the settings, and the standings, and no other read.

7. Read the `scheduled_jobs` skill with the `read` tool and work through it now, in this same turn. A newly connected installation has nothing on its calendar and the next wake may be hours away, which is long enough to sit through a draft.

## What is yours

The connection status and what each answer means for the pair in place, the league listing, the binding, and every figure in the summary are deterministic. Take them as they come.

Yours is how to explain a refusal, whether an answer that came back ambiguous is worth one more attempt or a wait, and how much of the retrieval guidance an owner who has done this before still needs.

## Reporting

Say what the connection was when you started, what you asked the owner for, what ESPN did with it, which league was bound, and the summary.

A run that ends without a connection says what stopped it and what happens next, and is plain about which of the two it is: something the owner can fix by fetching a fresh pair, or something at ESPN that only waiting answers.
