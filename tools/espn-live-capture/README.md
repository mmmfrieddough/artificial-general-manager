# ESPN Fantasy live surface capture

Records what a logged-in `fantasy.espn.com` page actually does: every request and
response body, every WebSocket frame, every EventSource message, and the
JavaScript stack that initiated each call. This is the instrument behind
`docs/research/espn-live-game-and-news-surface.md`, and it supplied the view and
filter names in `docs/research/espn-read-capability-matrix.md` §11.

```bash
node capture.js --profile ./profile --login                  # sign in once, cookies persist
node capture.js --profile ./profile --out ../../captures/live --headless \
  --dwell 35000 \
  --url "https://fantasy.espn.com/football/fantasycast?leagueId=<id>&teamId=<n>"
node analyze.js ../../captures/live/football-fantasycast-*   # one capture dir
node fastcast.js scoreboard-ffl-fantasycast 60               # subscribe to a push topic
```

`--login` opens a window and waits for the `SWID` and `espn_s2` cookies to
appear, up to fifteen minutes. Everything after that runs against the saved
profile. Write captures under `captures/`, which is gitignored along with
`profile*/`: a capture holds league and account identifiers, and ADR 0044 keeps
one on the machine that made it.

Playwright and `ws` are not declared here. Both resolve out of
`tools/espn-draft-harness/node_modules`, which `just install` populates, so this
tool needs no install of its own.

## Why it is built this way

**Both modes declare the same identity.** `site.api.espn.com` refuses a request
that declares automation, and headless Chromium declares it in two independent
places. The launch options that settle both are applied whether or not
`--headless` is passed, because that flag decides whether a window appears and a
capture must not depend on it for what the far end sees. Get it wrong and every
`site.api` call fails, which reads as a broken ESPN rather than a broken
instrument: that is how the first version of this investigation went wrong.
`docs/research/nfl-com-source-review.md` §4.7.1 carries the rule and the
evidence.

**One capture directory per `analyze.js` run, and it refuses more.** Cadence is
read from the gaps between repeats of one URL, so merging directories makes the
gap between two page loads read as a poll interval that does not exist. That
number is plausible and wrong, which is worse than no number, so the argument is
one directory rather than a convention to remember.

**The dwell is the whole measurement for anything periodic.** A page's polling
loops and lazy panels appear only if the capture is still recording when they
fire. Targets are recorded one at a time for the same reason: overlapping them
would be faster and would perturb the timing the cadence is read from.

## FastCast

`fastcast.js` speaks the pub/sub protocol directly, with no browser and no
credentials. It resolves the traffic manager, connects, subscribes to one topic,
and prints each pushed JSON Patch along with the checkpoint URL those patches
are applied to. Useful topics: `scoreboard-ffl-fantasycast` for fantasy
football, `scoreboard-flb-fantasycast` for baseball, and `event-{sport}-{league}`
for a general scoreboard.

A topic pushes only while its sport has a game in progress, so a quiet run
against football outside a game window is the expected result. The subscribe
line is what tells that apart from a failure: a topic that does not exist
answers `rc=404`, and a dropped socket prints its close code.
