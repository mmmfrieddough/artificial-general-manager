# ADR 0152: Telegram authenticates the dashboard owner

**Status:** Accepted. Amended by ADR 0166
**Date:** December 22, 2026

## Decision

An installation accepts a dashboard request for private data only with a recent Mini App launch signed by Telegram for its bot and its owner. The page address selects a view. The installation supplies the league and team.

Telegram's [public signature verification](https://core.telegram.org/bots/webapps#validating-data-for-third-party-use) lets the dashboard do this without the credential that sends messages as the bot. Both launch buttons use the same check. The browser keeps the launch in the current tab and sends it in the authorization header. The backend verifies each request, so navigation needs no session database, and a restart leaves the check unchanged.

A copied launch can be reused until it expires. The limit is one hour from issue, including across page changes and refreshes. Opening the Mini App again supplies a fresh launch.

The development preview uses the checkout's test data on loopback. Its separate entry point keeps local browser development independent of Telegram and HTTPS. Missing identity configuration prevents the authenticated service from starting.
