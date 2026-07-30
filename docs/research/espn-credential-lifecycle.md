# ESPN Credential Lifecycle Research

**Research date:** July 28, 2026
**Scope:** Acquisition, expiration evidence, failure classification, iPhone feasibility, and a proportionate personal-project recovery flow.

## Evidence quality and limitations

ESPN does not provide a supported OAuth or service-account flow for this private fantasy API use. The community integration relies on the authenticated browser cookies commonly named `SWID` and `espn_s2`.

There is no sufficiently reliable published lifetime for these credentials. Community reports suggest they may remain usable across browser sessions and for long periods, but that is observational evidence rather than a contract. Cookie metadata can include an optional expiration timestamp, but:

- the browser may omit it for a session cookie;
- a server can invalidate a cookie before its timestamp;
- multiple relevant cookies can have different attributes; and
- possession of an apparent future expiration does not prove the ESPN session remains valid.

The system must therefore validate credentials against the configured league rather than rely on a predicted expiration date.

## Failure classification

A `401` or `403` response is evidence, not a complete diagnosis. ESPN endpoint changes and other upstream failures have also produced broad authorization-like failures. The connection should use these externally meaningful states:

- `not_configured`
- `unknown`
- `valid`
- `suspected_invalid`
- `invalid`
- `upstream_unavailable`

A single ambiguous failure should normally move the connection to `suspected_invalid` and trigger bounded confirmation or comparison with other known requests. A positive validation failure can move it to `invalid`. Network errors, rate limiting, malformed upstream responses, and known endpoint breakage should remain distinguishable from credential failure.

## Approved initial setup and recovery flow

The authorized owner uses the existing private Telegram chat for both initial setup and later recovery:

1. The agent reports that the ESPN connection is not configured or appears invalid.
2. It provides generic instructions to sign in to ESPN, open a fantasy page for the intended league, and retrieve `SWID` and `espn_s2` from that browser session.
3. The same message includes iPhone-specific guidance to use an existing Safari cookie-inspection extension. The project will not build its own extension.
4. During initial setup, the owner sends the league ID and both cookie values. During rotation, only the cookie values are accepted; the configured league cannot be changed through the replacement operation.
5. OpenClaw invokes a privileged setup or replacement operation only for the paired/allowlisted owner in a private chat.
6. The operation never echoes credential values. It stages them, verifies the owner-supplied league and records its authenticated team/owner identity during setup, or matches the existing profile during replacement, and atomically installs the protected credential bundle only after successful validation.
7. The provider reads the current bundle for each operation, or uses safe modification-time invalidation, so a process restart is unnecessary.
8. The agent sends a concise success or failure result. Repeated expiration notices are deduplicated, and successful recovery clears the alert state.

Before setup completes, ESPN-dependent tools return a typed `not_configured` result and the event poller remains idle.

## Telegram security posture

This is an explicit simplicity tradeoff for a personal project:

- ordinary Telegram bot chats are cloud chats, not end-to-end encrypted secret chats;
- Telegram stores cloud-chat content, and the bot necessarily receives messages sent to it;
- the message may also be visible to OpenClaw and the language model during handling.

The project accepts that exposure for `SWID` and `espn_s2`, while reducing avoidable propagation:

- accept credentials only in the authorized private owner chat;
- reject group, channel, forwarded, and unauthorized submissions;
- never echo, quote, include in tool results, or write values to logs or history owned by this project;
- reject password submissions and explain that only cookie values are expected;
- use best-effort source-message deletion when the narrowly scoped Telegram capability is available and reliable;
- store the credential bundle outside the repository with restrictive permissions and atomic replacement; and
- keep an administrative recovery key outside Telegram.

Deletion is defense in depth, not a secrecy guarantee: Telegram Bot API deletion has time and permission constraints, and the value may already have passed through Telegram and the agent stack.

Current OpenClaw documentation exposes `deleteMessage` as a separately gated
Telegram action that is disabled by default. That is promisingly narrow, but
the pinned release still must prove that the action can target the triggering
incoming private message without exposing broader channel administration.
Current OpenClaw guidance also supports DM pairing and recommends explicit
numeric DM and command-owner allowlists for a one-owner bot when the ID is
known.

## iPhone and alternative paths

iOS Safari supports WebExtensions with a Cookies API, so an existing cookie inspection/export extension can make retrieval possible without a desktop. Cookie Editor is one candidate whose App Store listing describes cookie viewing and editing and whose source is publicly available. The exact extension and steps must be verified on the supported iOS version before publishing operator instructions.

The following remain lightly documented break-glass possibilities, not planned features:

- replace the protected bundle through SSH; or
- invoke a narrow phone automation/Shortcut that reaches an operator-controlled endpoint.

A Telegram Mini App or custom form is rejected for the initial design. A form displayed inside Telegram is not itself a secure storage mechanism; submitting outside the model-visible chat would require an additional hosted endpoint, authentication, TLS, deployment, and maintenance. Automated ESPN login and a custom iPhone extension are also rejected.

## Deployment configuration remaining outside Telegram

Telegram supplies the mutable ESPN installation profile and cookies, but deployment still requires:

- the Telegram bot token;
- one-time OpenClaw owner pairing/approval or a numeric owner allowlist;
- OpenAI/OpenClaw authentication;
- Gateway secrets;
- infrastructure or cloud-provider credentials;
- the administrative recovery key; and
- any key used to protect stored secrets.

These values remain deployment secrets or machine-local configuration and must not enter the repository.

## Revalidation triggers

Revisit this design if ESPN publishes a supported authorization flow, credential failures become frequent, OpenClaw can guarantee a secret input channel that bypasses model context, or the project gains additional users or operators.

## Sources

- [ESPN API discussion: authentication and reCAPTCHA](https://github.com/cwendt94/espn-api/discussions/128)
- [ESPN API discussion: current manual cookie retrieval](https://github.com/cwendt94/espn-api/discussions/150)
- [ESPN API discussion: lack of a user-friendly official acquisition path](https://github.com/cwendt94/espn-api/discussions/652)
- [ESPN API issue: a broad 403 caused by an endpoint change](https://github.com/cwendt94/espn-api/issues/539)
- [Apple: Safari Web Extensions on iOS](https://developer.apple.com/videos/play/wwdc2021/10104/)
- [Chrome Cookies API data model](https://developer.chrome.com/docs/extensions/reference/api/cookies)
- [Cookie Editor for iOS](https://apps.apple.com/us/app/cookie-editor/id6446215341)
- [Cookie Editor source](https://github.com/Moustachauve/cookie-editor)
- [Telegram FAQ](https://telegram.org/faq/)
- [Telegram privacy policy](https://telegram.org/privacy/)
- [Telegram Bot API `deleteMessage`](https://core.telegram.org/bots/api#deletemessage)
- [OpenClaw Telegram channel documentation](https://github.com/openclaw/openclaw/blob/main/docs/channels/telegram.md)
- [OpenClaw pairing documentation](https://docs.openclaw.ai/start/pairing)
