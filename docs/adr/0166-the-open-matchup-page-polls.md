# ADR 0166: An open matchup page keeps asking, for up to a day

**Status:** Accepted. Amends ADR 0152. Amended by ADR 0179
**Date:** December 24, 2026

## Decision

While it is visible, the matchup page asks for the saved figures again a second after each answer. Each request reads what the installation has already saved, so nothing runs for a page nobody is looking at. The season and sources pages load once, because the season odds change every few hours and the sources read grows with the history.

Server-sent events were rejected. The figures are saved to SQLite by other processes, which nothing announces, so the backend would have to poll the database to know when to push. A browser's event stream also cannot carry the authorization header, and a phone drops the connection whenever it sleeps.

A signed launch is accepted for 24 hours from issue instead of one, so that a page opened before the first game lasts through the night game. A copied launch works for as long, and gives only the read-only views. A separate session was rejected: it would be a second credential that can be copied in the same way.
