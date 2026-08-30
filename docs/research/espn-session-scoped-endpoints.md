# ESPN Session-Scoped Endpoints

**Research date:** August 30, 2026
**Status:** Dated observation. Not a specification, and it authorizes no
feature.
**Method:** Chrome driven through the DevTools protocol on a fresh profile,
recording every request across tabs while the league creator signed in and
browsed `fantasy.espn.com` and its league and team pages. Candidate URLs from
that capture were then replayed from the command line three ways: with no
cookie, with the test league manager's valid pair, and with a valid `SWID`
beside a corrupted `espn_s2`. Both accounts hold teams in `AGM Draft Test 02`
(league `2078126874`, season 2026); the creator also holds teams in
`AGM Draft Test 01` and `AGM Capability Test 03`.

**Scope:** Whether a credential pair can be checked without naming a league,
and where the leagues an account belongs to can be read. It does not revisit
the error taxonomy or the read surface, which
`docs/research/espn-read-capability-matrix.md` §6 owns.

## 1. A credential check that names no league

| Endpoint | No cookie | Valid pair | Valid `SWID`, corrupted `espn_s2` |
| --- | --- | --- | --- |
| `GET presence.fantasy.espn.com/apis/v1/heartbeat` | `401` | **`204`** | `401` |
| `GET lm-api-communication.fantasy.espn.com/apis/v3/communication/lastReadByMember` | `409` | `200` | `409` |
| `GET lm-api-reads.fantasy.espn.com/apis/v3/games/ffl/seasons/{season}/players` | `200` | `200` | `200` |
| `GET lm-api-reads.fantasy.espn.com/apis/v3/games/ffl/seasons/{season}` | `200` | `200` | `200` |

**Observed.** The heartbeat takes its identity entirely from the session. It
carries no league, no `SWID` in path or query, and returns an empty body, so a
`204` is the narrowest available evidence that an `espn_s2` is currently
accepted. The query the browser sends is
`?platform=espn-fantasy-web&location=other&attribute=game%3Affl`, and the
`platformVersion` the site includes is not required for the answer.

**It is a presence heartbeat, not an authentication API.** Its purpose is to
register that a session is active, so calling it has a side effect on ESPN's
own view of the account, and nothing published says it will keep this shape.

**Observed.** The season and player reads are public: identical bytes with no
cookie at all. Neither can serve as a credential check, which is what made a
league read the only known gate before this.

## 2. Where an account's leagues are readable

| Endpoint | Gated | Carries |
| --- | --- | --- |
| `GET fan.api.espn.com/apis/v2/fans/{SWID}` | no | league id, league name, season, team id, commissioner flag |
| `GET lm-api-communication…/communication/lastReadByMember` | yes | `leagueId.segment.season` keys only |

**Observed.** `fan.api` answers `200` with no cookie, with a corrupted
`espn_s2`, and to a session belonging to a different account, so possession of
a `SWID` is the whole of what it requires. **The `SWID` must be
percent-encoded**; sent with literal braces the path returns `404`, and
`/fans/me` returns `400` rather than resolving the caller.

Fantasy entries are `preferences[]` members with `typeId: 9`. Each carries
`metaData.entry` with `entryId`, `seasonId`, `gameId`, and a `groups[]` array
whose members carry `groupId`, `groupName`, and `groupManager`.

| Field | Value |
| --- | --- |
| `groups[].groupId` | the league id |
| `groups[].groupName` | the league name, `AGM Draft Test 02` |
| `groups[].groupManager` | whether this account is the league's commissioner |
| `entryId` | the team id; `4` for the manager account, matching its team |
| `seasonId` | the season the entry belongs to |
| `name` | **the game name, `Fantasy Football 2026`, not the team name.** Identical on every entry and under every credential |

**Observed.** An account in three leagues returns three entries, one per
league, each with its own `groupName` and `groupId`. The team name appears
nowhere in this response under any credential.

**Observed.** The response is larger under a session matching the `SWID` in the
path: 6302 bytes against 5815. The added fields are
`metaData.entry.currentLineup`, `metaData.entry.lineup`,
`entryMetadata.scoringTypeName`, `entryMetadata.leagueSubTypeName`,
`groups[].draftTypeName`, and `restrictionTypeName`. A valid session asking
about a different account's `SWID` returns the anonymous form, and this held in
both directions across the two accounts.

**That difference is not a safe wrong-account test.** It rests on optional
fields being present, and every team observed here has a drafted roster. A team
with no lineup set may plausibly omit `currentLineup` while the session is
perfectly valid, which would read as a mismatch. Establishing that needs an
account in a league before its draft.

## 3. What the site itself does, and does not do

**Observed.** The signed-in state on `espn.com` and `fantasy.espn.com` is not
established by a server call carrying `espn_s2`. `secure.espn.com/core/api/v0/nav/index`,
`secure.espn.com/core/fantasy/?xhr=1&render=true`, and
`fan.api.espn.com/apis/v2/fans?zipcode=…` each returned **byte-identical**
responses signed in and signed out. The page bundle reads `guest.loggedIn` and
`guest.profile.swid` from the Disney OneID client (`cdn.registerdisney.go.com/v4/OneID.js`),
which is a different credential from the fantasy session cookie.

The consequence is that a "generic ESPN" login check would answer a question
about a Disney session rather than about `espn_s2`. What exists instead is
fantasy-scoped and league-free, which is §1.

## 4. Limits

One capture, one day, two accounts that share a league. Both endpoints in §1
are being read for something other than their stated purpose, and neither is
documented. The multi-league listing was observed on an account that created
all three of its leagues, so a member who merely joined one is untested. No
endpoint here was probed for rate limiting or a blocking threshold.
