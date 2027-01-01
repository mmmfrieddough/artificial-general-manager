# ADR 0179: The open matchup page follows saved answers

**Status:** Accepted. Amends ADR 0166. Amended by ADR 0193
**Date:** December 27, 2026

## Decision

A visible matchup page receives the current view and then changes by server-sent events. The first odds after a play can now take less time to compute than a page spends waiting to ask for them. Refinements can come several times in that wait.

After committing a readable answer the model sends a nonblocking Unix datagram to wake the private reader. This includes refinements between the answers kept permanently. The signal carries no odds. The reader builds the view from SQLite as before, including scores and failures when there are no odds. A quiet second calls for another read, so a lost signal, a score change, or a poll growing stale needs no further play.

The web process shares the read among open pages and keeps only the latest view for a slow one. Each page uses streaming fetch to send the signed Telegram launch in the authorization header. The stream ends when that launch reaches 24 hours. A heartbeat distinguishes quiet games from a lost connection.

A hidden page disconnects. On return or after a broken connection it asks for the current view again. Nothing replays the intervening updates, calls a source, or asks for a calculation. The season and sources pages still load once.
