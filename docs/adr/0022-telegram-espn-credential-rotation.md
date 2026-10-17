# ADR 0022: Accept owner-only Telegram delivery for ESPN connection setup and credential rotation

**Status:** Accepted; setup flow extended by ADR 0028; delivery moved out of the model's path by ADR 0102
**Date:** July 28, 2026

## Context

Private ESPN league access uses browser session cookies, principally `SWID`
and `espn_s2`. Their supported lifetime and renewal protocol are undocumented.
Manual browser retrieval remains the dependable recovery mechanism.

The product is a single-owner, for-fun personal installation whose only
required phone control surface should be its existing private Telegram chat.
An SSH identity or Apple Shortcut on the phone would preserve stronger secret
isolation but create a second maintained operator path. A custom Telegram form
would require a hosted HTTPS endpoint and its own authentication and
deployment surface. Automated ESPN login would require password or browser
state, CAPTCHA/MFA handling, and significantly more maintenance.

Sending session cookies to the bot means Telegram cloud storage, OpenClaw
conversation state, and the model provider may receive them. Deleting a
message later cannot retract copies already processed or backed up.

## Decision

Use the authorized owner's private Telegram conversation for both:

- initial one-league connection using league ID, `SWID`, and `espn_s2`; and
- later atomic replacement of `SWID` and `espn_s2` without changing the
  configured league.

Expose narrow connection-maintenance tools through the ESPN MCP adapter.
Initial setup is available while unconfigured or through an explicit
owner-confirmed reconfiguration. Credential replacement is bound to the
existing installation profile.

Apply these controls:

- require the authorized owner identity and private-chat context;
- reject group, channel, forwarded-message, and unauthorized-sender input;
- accept both cookies together and never accept an ESPN password;
- never echo values in agent text, tool results, errors, notifications, normal
  logs, repository files, or fixtures;
- during initialization, verify the owner-supplied private league and record
  its authenticated team/owner identity; during replacement, require the
  configured league and recorded identity to match before atomic installation;
- preserve the active bundle on malformed, partial, wrong-account,
  wrong-league, or upstream-indeterminate validation;
- reload the protected mutable file per operation or on modification so the
  MCP child and Fantasy Events recover without restart;
- best-effort delete the originating Telegram message only when the pinned
  OpenClaw surface offers a sufficiently narrow operation;
- deduplicate authentication-failure notices and send one recovery
  confirmation.

Notifications say authentication is no longer working unless evidence truly
supports expiration. They identify the two required cookies, explain generic
browser retrieval, and include iPhone Safari instructions using an existing
cookie-inspection extension granted access only to ESPN.

This is an explicit exception to the ordinary rule that credentials never
enter model-visible context. The exception is accepted for this threat model,
not presented as a generally secure hosted-service design.

## Consequences

- Normal phone onboarding and recovery require only Telegram plus an existing
  means of inspecting Safari's `HttpOnly` ESPN cookies.
- No AGM-specific phone SSH key, script, custom form, endpoint, or browser
  extension is required.
- The protected credential bundle is mutable installation auth state rather
  than purely declarative infrastructure secret material.
- OpenClaw transcripts, provider requests, Telegram history, or encrypted
  backups may retain submitted values. Message deletion is hygiene, not
  revocation. `NFR-OBS-014` later extended transcript retention to a full
  season for owner review, so a submitted value now persists on the host well
  past its own rotation rather than incidentally. The owner accepted this
  knowingly for a single-owner, single-machine deployment; redaction stays best
  effort at capture and no retroactive scrubbing is planned. The reconsideration
  trigger below is unchanged and still governs.
- A fresh rebuild can omit ESPN credentials and accept them again through the
  setup conversation.
- Multiple owners, a hosted/multi-tenant deployment, materially broader
  credential impact, or demonstrated leakage triggers mandatory
  reconsideration.

## Alternatives rejected

- Require SSH or Tailscale credential replacement as the normal phone flow.
- Implement an Apple Shortcut as a planned product feature.
- Paste credentials into a custom Telegram Mini App backed by a new operator
  endpoint.
- Build or distribute a custom iPhone Safari extension.
- Store the ESPN password or automate login, CAPTCHA, MFA, or browser sessions.
- Add local MCP OAuth.

Direct protected-file replacement over SSH and a personal Apple Shortcut
remain uncommitted break-glass possibilities, not roadmap features.
