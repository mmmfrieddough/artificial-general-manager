# ADR 0183: Live injury reports change who can play the remaining snaps

**Status:** Accepted
**Date:** December 28, 2026

## Context

A player with no more work after an injury may be out, or he may be back on the field without the ball. After an injury announcement the live model expected roughly twice the remaining work players actually got. Treating everyone as out would miss the half who got more.

## Decision

In a game under way, resolve play announcements, game notes, and changes of fantasy designation as of the requested read. An announcement can first appear on any copy of a play. Follow corrections, and pass over ambiguous names. A ruling for this game ends the player's remaining work. A return announcement or later participation restores availability. The disappearance of a note alone establishes neither.

For a quarterback, back, receiver, or tight end whose return is uncertain, draw one delay per simulated game in his team's offensive snaps, including the possibility of missing all that remain. Estimate the delay from the wait to the next opportunity, allowing for how often the player normally gets one. Preserve everything already scored.

Availability determines who can take a play. The choice among them and how well the offense performs are separate questions. There is no general efficiency penalty on return. The historical comparisons found no clear reduction in yards per attempt, carry, or target.

This leaves pregame absences and season odds alone.
