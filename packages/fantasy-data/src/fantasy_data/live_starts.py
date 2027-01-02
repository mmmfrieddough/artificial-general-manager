"""Where an NFL game in progress stands, worked out from what the recorder kept,
for the game model to go on from.

A play, the score, and the players' stat lines can each reach ESPN's push some
seconds before the others. A score counts from the first of them to show it, and
a play's own credits stand in for a stat line that does not have them yet.
"""

import re
from collections import Counter, defaultdict
from collections.abc import Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime, timedelta
from itertools import groupby
from typing import Any, cast

from fantasy_engine.nfl_model import (
    PASSER,
    RECEIVER,
    RUNNER,
    Line,
    Next,
    Opportunity,
    Overtime,
    ShortRuns,
    Snapshot,
    State,
    Team,
    defense,
    field_goal,
    touchdown,
)
from fantasy_engine.play_by_play.passer import active_passer, short_runs
from fantasy_engine.promoted_passer import LEAD_PASSER
from fantasy_state import LIVE, NFL_CLUB, STOPPAGES, LiveRecord, SqliteHistory

from .game_inputs import GameInput
from .live_injuries import with_reports
from .plays import END_OF_GAME

type Fields = Mapping[str, Any]
type Pair = tuple[int, int]
type Credits = tuple[int, int, dict[int, int]]
"""A player, the stat that counts his plays of this kind, and what one gave him."""

# ESPN's ids for the types of play read here.
END_PERIOD = "2"
RUSH = "5"
SACK = "7"
PENALTY = "8"
OWN_FUMBLE = "9"
BLOCKED_PUNT = "17"
BLOCKED_FIELD_GOAL = "18"
SAFETY = "20"
CATCH = "24"
INTERCEPTION = "26"
LOST_FUMBLE = "29"
MUFFED_PUNT = "30"
KICKOFF_TOUCHDOWN = "32"
PUNT_TOUCHDOWN = "34"
INTERCEPTION_TOUCHDOWN = "36"
BLOCKED_PUNT_TOUCHDOWN = "37"
BLOCKED_FIELD_GOAL_TOUCHDOWN = "38"
FUMBLE_TOUCHDOWN = "39"
PUNT = "52"
KICKOFF = "53"
FIELD_GOAL = "59"
MISSED_FIELD_GOAL = "60"
HALFTIME = "65"
PASS_TOUCHDOWN = "67"
RUSH_TOUCHDOWN = "68"
END_OF_REGULATION = "79"
SACK_LOST_FUMBLE = "80"

_ENDS = frozenset({END_PERIOD, HALFTIME, END_OF_GAME, END_OF_REGULATION})

_FIELD_GOALS = frozenset(
    {
        FIELD_GOAL,
        MISSED_FIELD_GOAL,
        BLOCKED_FIELD_GOAL,
        BLOCKED_FIELD_GOAL_TOUCHDOWN,
    }
)
_TURNOVERS = frozenset({LOST_FUMBLE, MUFFED_PUNT, FUMBLE_TOUCHDOWN, SACK_LOST_FUMBLE})
_BLOCKS = frozenset(
    {
        BLOCKED_PUNT,
        BLOCKED_FIELD_GOAL,
        BLOCKED_PUNT_TOUCHDOWN,
        BLOCKED_FIELD_GOAL_TOUCHDOWN,
    }
)
_RETURNED = {
    KICKOFF_TOUCHDOWN: (101, 105),
    PUNT_TOUCHDOWN: (102, 105),
    INTERCEPTION_TOUCHDOWN: (103, 94, 105),
    FUMBLE_TOUCHDOWN: (104, 94, 105),
    SACK_LOST_FUMBLE: (104, 94, 105),
    BLOCKED_PUNT_TOUCHDOWN: (93, 105),
    BLOCKED_FIELD_GOAL_TOUCHDOWN: (93, 105),
}
"""The stats a touchdown on each kind of return counts in, its own first."""

_CLOCK_RUNS = frozenset({RUSH, CATCH, SACK, OWN_FUMBLE})
_TOUCHDOWNS = (4, 25, 43)
"""Those thrown, run in, and caught."""

_GAMEBOOK = {
    "ARI": "ARZ",
    "BAL": "BLT",
    "CLE": "CLV",
    "HOU": "HST",
    "LAR": "LA",
    "WSH": "WAS",
}
"""The clubs a play's text abbreviates otherwise than ESPN does."""

_TIMEOUT = re.compile(r"Timeout #(\d) by (\w+)")
_LOST_CHALLENGE = re.compile(r"(\w[\w. ]*) challenged .*\(Timeout #(\d)", re.DOTALL)
_ENFORCED = re.compile(r"PENALTY on (\w+).*enforced (?!between)", re.DOTALL)
"""The club a penalty was enforced against. One enforced between downs came after
the play, so it does not extend the period."""
_TRIED = re.compile(r"extra point|two-point| kick\)", re.IGNORECASE)
_FAILED = re.compile(r"no good|blocked|fail", re.IGNORECASE)
_OUT_OF_BOUNDS = re.compile(r"\bob at\b|out of bounds")

_RECOVERED = re.compile(r"recovered by", re.IGNORECASE)
_SPOT = re.compile(r"\b(?:at|to) (?:(\w+) )?(\d+)\b")
_KICKED = re.compile(r"\bpunts\b|\bkicks\b")
_GAIN = re.compile(r"for (-?\d+) yards?|for no gain|(\d+) yard field goal")

_PLAY_CLOCK = 40

_ONE_PLAY = 13
"""The most seconds a down can start with and run out the clock by itself."""

_LONGEST_RUN = 75
"""Seconds the clock can run from one snap with no other, a little over the 67
that is the most seen."""

_LINES_BEHIND = timedelta(minutes=2)
"""How long after a play its credits can stand in for a stat line, once another
play or the end of the quarter follows it. ESPN's lines have them within
seconds, and one that never does differs for good reason."""


@dataclass(frozen=True, slots=True)
class LiveStart:
    snapshot: Snapshot
    """Without a state where the game has not kicked off."""

    up_next: Next = Next.DOWN
    receives_second: int | None = None
    """The side that receives the second half's kickoff, 0 for home."""

    running: bool = False
    play_clock: int = _PLAY_CLOCK
    clock: str = field(default="", compare=False)
    """The quarter, or overtime, and its time left, as a person would write them."""

    last_play: str = field(default="", compare=False)
    """What ESPN says of the last play counted here."""

    latest: Fields | None = field(default=None, compare=False)
    """That play, under ESPN's own names."""

    plays: tuple[int, ...] = field(default=(), compare=False)
    """ESPN's id for each play counted here, in order."""

    played: object = field(default=None, compare=False)
    """What the plays and stats alone say, without the clock or any injury report."""

    heard_at: datetime | None = field(default=None, compare=False)
    """When ESPN's push was last heard, whether or not it changed anything. Two
    starts that differ only here give the same forecast."""


@dataclass(frozen=True, slots=True)
class _Moment:
    score: Pair
    up_next: Next
    side: int
    """The side with the ball, or the one trying or kicking off."""

    spot: tuple[int, int, int] = (15, 1, 10)
    """Yards to the goal, the down, and yards to go."""


class _Unknown(Exception):
    """Why a game cannot be gone on from."""


def live_start(
    history: SqliteHistory, game: GameInput, *, season: int, now: datetime
) -> LiveStart | str:
    """Where the game stood at `now`, or why the model cannot go on from it."""
    if game.incomplete is not None:
        return game.incomplete
    latest = history.latest_attempt(by=now.timestamp())
    if latest is None:
        return "nothing has been recorded"
    at = latest.attempt_id
    record = history.live_game_at(season=season, game_id=game.game.game_id, at=at)
    heard = history.last_kept(source=LIVE, season=season, at=at)
    clubs = history.nfl_schedule(season=season, kind=NFL_CLUB, at=at)
    try:
        found = _start(game, record, clubs=clubs, now=now)
    except _Unknown as reason:
        return str(reason)
    if found.snapshot.state is not None and found.up_next != Next.NOTHING:
        names = {}
        for side, team in enumerate((game.game.home_team_id, game.game.away_team_id)):
            if team in clubs:
                name = clubs[team]["abbrev"]
                names[name] = names[_GAMEBOOK.get(name, name)] = side
        downs = _downs(game, record.plays)
        state = replace(found.snapshot.state, seconds=0)
        if state.overtime is not None:
            state = replace(state, overtime=replace(state.overtime, seconds=0))
        found = replace(
            found,
            played=(replace(found.snapshot, state=state), found.up_next, downs),
            snapshot=with_reports(
                history,
                found.snapshot,
                season=season,
                week=game.game.scoring_period,
                at=at,
                plays=record.plays,
                downs=downs,
                clubs=names,
            ),
        )
        found.snapshot.prior_passers = _prior_passers(
            history, found.snapshot, season, game.game.scoring_period, at
        )
    if heard is None:
        return found
    return replace(found, heard_at=datetime.fromtimestamp(heard.finished_at, UTC))


def prior_rushing(
    history: SqliteHistory, season: int, at: int, games: Iterable[int]
) -> tuple[dict[tuple[int, int], tuple[int, ...]], dict[int, ShortRuns]]:
    """Return yards to go by (club, runner) and keeper history by club.
    A pass or sack suggests the runner filled in at quarterback, so omit
    that game from his specialist history."""
    distances: dict[tuple[int, int], list[int]] = defaultdict(list)
    keepers: dict[int, list[tuple[int, bool]]] = defaultdict(list)
    for game in games:
        previous = history.live_game_at(season=season, game_id=game, at=at)
        passed = {
            pid for pid, line in previous.stats.items() if line.get(0) or line.get(64)
        }
        dropbacks: dict[int, Counter[int]] = defaultdict(Counter)
        runners: dict[int, list[int]] = defaultdict(list)
        carries = []
        for play in previous.plays.values():
            start = play.get("start", {})
            club = start.get("team")
            if club is None:
                continue
            for pid, stat, _ in _credits(play):
                if stat in (0, 64):
                    passed.add(pid)
                    dropbacks[club][pid] += 1
                if stat == 23 and start.get("distance", 0) > 0:
                    text = play["text"].lower()
                    if "kneel" in text or "scrambl" in text:
                        continue
                    carries.append((club, pid, start["distance"]))
                    if start["distance"] == 1 and start.get("down") in (3, 4):
                        runners[club].append(pid)
        for club, pid, distance in carries:
            if pid not in passed:
                distances[club, pid].append(distance)
        for club, runs in runners.items():
            keepers[club].extend(short_runs(dropbacks[club], runs))
    return (
        {key: tuple(sorted(values)) for key, values in distances.items()},
        {club: tuple(plays) for club, plays in keepers.items()},
    )


def _prior_passers(
    history: SqliteHistory, snapshot: Snapshot, season: int, week: int, at: int
) -> Team:
    """The latest starter-sized projection already recorded for each replacement."""
    prior: dict[int, Line] = {}
    for side, team in enumerate(snapshot.sides):
        starter = max(team, key=lambda pid: team[pid].get(0, 0))
        pid = active_passer(snapshot, side, starter)
        if not pid:
            continue
        for year in range(season, 2017, -1):
            lines = history.projections_at(
                season=year,
                player_ids=[pid],
                weeks=range(1, week if year == season else 19),
                at=at,
            )
            for key in sorted(lines, reverse=True):
                if lines[key].get(0, 0) >= LEAD_PASSER:
                    prior[pid] = lines[key]
                    break
            if pid in prior:
                break
    return prior


def _downs(
    game: GameInput, plays: Mapping[int, Fields]
) -> dict[int, tuple[int, Opportunity]]:
    """Number possessions locally so even plays without a drive ID stay grouped."""
    clubs = {game.game.home_team_id: 0, game.game.away_team_id: 1}
    players = {pid: side for side, roster in enumerate(game.sides) for pid in roster}
    downs = {}
    drive = 0
    previous = link = None
    for number, play in sorted(plays.items()):
        kind = play["type"]["id"]
        if kind in (HALFTIME, KICKOFF, PUNT) or kind in _FIELD_GOALS:
            previous = None
        if kind in STOPPAGES:
            continue
        for actor, stat, _ in _credits(play):
            if stat not in (0, 23, 64):
                continue
            start = play["start"]
            side = players.get(actor, clubs.get(start.get("team")))
            if side is None:
                continue
            # The first push often lacks the drive. A link arriving partway
            # through the same possession does not begin another one.
            current = play.get("drive")
            if side != previous or (current and link and current != link):
                drive += 1
                link = None
            previous, link = side, current or link
            downs[number] = (
                side,
                Opportunity(
                    drive,
                    passer=actor if stat == 0 else 0,
                    runner=actor if stat == 23 else 0,
                    target=_roles(play).get("receiver", 0) if stat == 0 else 0,
                    sack=actor if stat == 64 else 0,
                    distance=start.get("distance", 0),
                ),
            )
    return downs


def _start(
    game: GameInput,
    record: LiveRecord,
    *,
    clubs: Mapping[int, Fields],
    now: datetime,
) -> LiveStart:
    kickoff = game.game.kickoff
    state = record.state
    if state is None and kickoff is not None and now >= kickoff:
        raise _Unknown("it should have kicked off, and its live state was never read")
    plays = [play for _, play in sorted(record.plays.items())]
    counted = {
        play_id: play
        for play_id, play in sorted(record.plays.items())
        if play["type"]["id"] not in STOPPAGES
    }
    moves = list(counted.values())
    if state is not None and state["status"] == "pre" and moves:
        raise _Unknown("its live state has not been read since it kicked off")
    if state is None or state["status"] == "pre" or (not moves and _opening(state)):
        return LiveStart(_snapshot(game, None, None, (0, 0), ({}, {})))

    sides = {game.game.home_team_id: 0, game.game.away_team_id: 1}
    shown = _shown(state, sides)
    if state["status"] == "post":
        if not state["type"].startswith("STATUS_FINAL"):
            raise _Unknown(f"ESPN gives its status as {state['type']}")
        over = State(0, shown[0] - shown[1], 15, 1, 10, 0, 0)
        recorded = _by_side(game, record.stats)
        ended = LiveStart(_snapshot(game, over, 0, shown, recorded), Next.NOTHING)
        if not moves:
            return ended
        return replace(
            ended,
            clock=played_at(moves[-1]),
            last_play=moves[-1]["text"],
            latest=moves[-1],
            plays=tuple(counted),
        )
    if not moves:
        raise _Unknown("none of its plays has been read")
    period, clock = _clock(state, moves[-1])
    if period > 5:
        raise _Unknown("it is in a second overtime")
    # Until overtime's kickoff is read, who receives is not known, so the game is
    # left level at the end of regulation.
    kickoff_due = period == 5 and all(
        play["period"]["number"] < 5 or play["type"]["id"] == PENALTY for play in moves
    )
    if kickoff_due:
        period, clock = 4, 0

    names = _names(sides, clubs)
    last = _last(moves)
    # A review can hold the last play out of the lines until it is decided, but
    # none outlasts the quarter.
    waiting = None if plays[-1]["type"]["id"] in _ENDS else moves[last]
    lines, unseen = _lines(game, moves, record.stats, sides, now, waiting)
    moment = _moment(moves, last, shown, unseen, sides, names)
    seconds = 900 * max(0, 4 - period) + clock
    receives_second = _receives_second(moves, sides)
    ran_out = clock == 0 and period in (2, 4, 5) and moment.up_next != Next.TRY
    closed = kickoff_due or _closed(state, plays[-1])
    if ran_out and moment.up_next == Next.DOWN and not closed:
        if not _fouled(moves[-1], moment, period, sides, names):
            # The play it ran out on may not have been read yet.
            raise _Unknown("its clock ran out, and ESPN has not ended the period")
        moment, ran_out = replace(moment, up_next=Next.UNTIMED), False
    break_due = ran_out and period == 2
    if break_due or (period == 3 and moves[-1]["period"]["number"] < 3):
        if receives_second is None:
            raise _Unknown("who receives the second half's kickoff is not known")
        moment = _Moment(moment.score, Next.KICKOFF, 1 - receives_second)
        seconds, left = 1800, (3, 3)
    else:
        left = _timeouts(plays, period, names)

    side = moment.side
    overtime = None
    if period == 5:
        overtime = Overtime(clock, _possessions(moves, side, sides))
    running, play_clock = _running(plays, moves[-1], moment, seconds, clock)
    return LiveStart(
        _snapshot(
            game,
            State(
                0 if overtime else seconds,
                moment.score[side] - moment.score[1 - side],
                *moment.spot,
                left[side],
                left[1 - side],
                overtime,
            ),
            side,
            moment.score,
            lines,
        ),
        moment.up_next,
        receives_second,
        running,
        play_clock,
        clock="Halftime"
        if break_due or state["type"] == "STATUS_HALFTIME"
        else _written(period, clock),
        last_play=moves[-1]["text"],
        latest=moves[-1],
        plays=tuple(counted),
    )


def _snapshot(
    game: GameInput,
    state: State | None,
    offense: int | None,
    score: Pair,
    recorded: tuple[Team, Team],
) -> Snapshot:
    return Snapshot(
        key=str(game.game.game_id),
        sides=game.sides,
        positions=game.positions,
        state=state,
        offense=offense,
        score=score,
        recorded=recorded,
        prior_carries=game.prior_carries,
        short_runs=game.short_runs,
        questionable=game.questionable,
    )


def _seconds(clock: str) -> int:
    minutes, _, seconds = clock.rpartition(":")
    return 60 * int(minutes or 0) + int(float(seconds))


def _opening(state: Fields) -> bool:
    return bool(state["period"] <= 1 and _seconds(state["clock"]) in (0, 900))


def _closed(state: Fields, last: Fields) -> bool:
    return (
        state["type"] in ("STATUS_HALFTIME", "STATUS_END_PERIOD")
        or last["type"]["id"] in _ENDS
    )


def played_at(play: Fields) -> str:
    """The quarter, or overtime, and the time left in it once a play was over."""
    return _written(play["period"]["number"], int(play["clock"]["value"]))


def _written(period: int, clock: int) -> str:
    return f"{'OT' if period > 4 else f'Q{period}'} {clock // 60}:{clock % 60:02d}"


def _clock(state: Fields, last: Fields) -> tuple[int, int]:
    """The quarter, and its seconds left. The clock and the last play can each
    be ahead of the other, and time only runs down."""
    shown = state["period"], -_seconds(state["clock"])
    played = last["period"]["number"], -int(last["clock"]["value"])
    if (
        state["type"] == "STATUS_IN_PROGRESS"
        and shown[0] == played[0]
        and shown[1]
        and shown[1] - played[1] > _LONGEST_RUN
    ):
        # ESPN's clock can be set wrong and stay there while plays are snapped.
        # One at 0:00 is believed: the last plays may not have been read yet.
        shown = played
    period, elapsed = max(shown, played)
    return period, -elapsed


def _receives_second(moves: Sequence[Fields], sides: Mapping[int, int]) -> int | None:
    """The side that kicked off the game, which receives the second half's."""
    first = next((play for play in moves if " kicks " in play["text"]), None)
    if first is None:
        return None
    # The opening kickoff is missing from the plays read where the first one
    # there comes after a score, unless that score is its own return.
    after = _after(first)
    opening = not any(after) or (first["scoringPlay"] and not min(after))
    return sides.get(first["start"].get("team")) if opening else None


def _shown(state: Fields, sides: Mapping[int, int]) -> Pair:
    score = [0, 0]
    for club in state["competitors"]:
        score[sides[club["id"]]] = int(club["score"] or 0)
    return score[0], score[1]


def _after(play: Fields) -> Pair:
    return int(play["homeScore"]), int(play["awayScore"])


def _down(play: Fields) -> int:
    """The down a play leaves, and 0 or less where it leaves none."""
    return int(play["end"].get("down", 0))


def _last(moves: Sequence[Fields]) -> int:
    """The index of the play the game goes on from."""
    # A penalty on a try, or before the kickoff after it, says nothing of the ball.
    index = len(moves) - 1
    while index and moves[index]["type"]["id"] == PENALTY and _down(moves[index]) < 1:
        index -= 1
    return index


def _standing(moves: Sequence[Fields]) -> Pair:
    """The score the plays support. A play that is no score can be the first to
    show the try before it, worth 2 at most. One that adds more than that lost its
    points to a penalty or a review, and its entry kept them."""
    home = away = 0
    for play in moves:
        after = _after(play)
        if play["scoringPlay"] or (after[0] - home <= 2 and after[1] - away <= 2):
            home, away = max(home, after[0]), max(away, after[1])
    return home, away


def _moment(
    moves: Sequence[Fields],
    index: int,
    shown: Pair,
    unseen: int | None,
    sides: Mapping[int, int],
    names: Mapping[str, int],
) -> _Moment:
    """What follows the play at `index`. `unseen` is the side whose stat lines hold
    a touchdown no play has shown."""
    last = moves[index]
    after = _after(last)
    if scored := last["scoringPlay"]:
        before = _standing(moves[:index])
    else:
        standing = shown
        if any(after):
            home, away = _standing(moves[: index + 1])
            standing = max(home, shown[0]), max(away, shown[1])
        elif index:
            # ESPN can push a play as 0-0 at first, whatever the score is. The
            # play before it can keep points since taken back, which the game's
            # own score does not.
            after = _after(moves[index - 1])
        before = after = min(after[0], standing[0]), min(after[1], standing[1])
    score = max(shown[0], after[0]), max(shown[1], after[1])
    if score == before and unseen is not None:
        score = before[0] + 6 * (unseen == 0), before[1] + 6 * (unseen == 1)

    gains = score[0] - before[0], score[1] - before[1]
    if gains == (0, 0):
        end = last["end"]
        side_now, down = sides.get(end.get("team")), _down(last)
        spot = end.get("yardsToEndzone", 0)
        if side_now is None or not 1 <= down <= 4 or not 1 <= spot <= 99:
            raise _Unknown("who has the ball, and where, is not known")
        start = last["start"]
        if (
            last["type"]["id"] in (MISSED_FIELD_GOAL, BLOCKED_FIELD_GOAL)
            and start.get("team") != end.get("team")
            and start.get("yardsToEndzone") == 100 - spot
        ):
            # ESPN leaves the ball where it was snapped.
            spot = _taken_over(last, side_now, names)
        # A penalty can leave more to go than there is field.
        to_go = min(max(1, end["distance"]), spot)
        return _Moment(score, Next.DOWN, side_now, (spot, down, to_go))
    side = int(gains[1] > gains[0])
    if gains[side] == 2:
        # The side that gave up a safety kicks to the other from its own 20.
        return _Moment(score, Next.DOWN, side, (65, 1, 10))
    tried = scored and _TRIED.search(last["text"])
    if gains[side] == 6 and not gains[1 - side] and not tried:
        return _Moment(score, Next.TRY, side)
    return _Moment(score, Next.KICKOFF, side)


def _fouled(
    last: Fields,
    moment: _Moment,
    period: int,
    sides: Mapping[int, int],
    names: Mapping[str, int],
) -> bool:
    """Whether the defense fouled on the play that ran out the clock, which gives
    the offense an untimed down unless it has already won."""
    side, other = moment.side, 1 - moment.side
    fouled = _ENFORCED.search(last["text"])
    return (
        fouled is not None
        and last["clock"]["value"] <= _ONE_PLAY
        and sides.get(last["start"].get("team")) == side
        and names.get(fouled[1]) == other
        and (period == 2 or moment.score[side] <= moment.score[other])
    )


def _taken_over(kick: Fields, side: int, names: Mapping[str, int]) -> int:
    """How far the side taking over a field goal that failed has to go: from where
    a blocked one was picked up or run to, or else from where it was kicked or its
    own 20, whichever is farther out."""
    _, *recovered = _RECOVERED.split(kick["text"])
    if recovered and (spots := _SPOT.findall(recovered[-1].partition("PENALTY")[0])):
        club, yards = spots[-1]
        return 100 - int(yards) if names.get(club) == side else int(yards)
    # A kick's yards include the 10 of the end zone.
    return min(80, 110 - _yards(kick))


def _possessions(
    moves: Sequence[Fields], now: int, sides: Mapping[int, int]
) -> tuple[int, ...]:
    """The sides that have had the ball in overtime, in order, up to the one with it
    now."""
    had: list[int] = []
    for play in moves:
        began = sides.get(play["start"].get("team"))
        kind, text = play["type"]["id"], play["text"]
        if play["period"]["number"] < 5 or began is None:
            continue
        if kind == PENALTY or "No Play" in text:
            continue
        # The side kicking off is not one that had the ball.
        if " kicks " not in text:
            had.append(began)
        if _KICKED.search(text) or _intercepted(play):
            had.append(1 - began)
    return tuple(side for side, _ in groupby((*had, now)))


def _running(
    plays: Sequence[Fields], last: Fields, moment: _Moment, seconds: int, clock: int
) -> tuple[bool, int]:
    """Whether the clock runs before the next snap, and the play clock left.
    `seconds` is what is left of regulation, or of overtime."""
    # Going out of bounds keeps the clock stopped until the snap only in the
    # last two minutes of the first half and the last five of the second.
    late = seconds <= 300 or 1800 < seconds <= 1920
    runs = (
        moment.up_next == Next.DOWN
        and plays[-1] is last
        and last["type"]["id"] in _CLOCK_RUNS
        and last["start"].get("team") == last["end"].get("team")
        and not (late and _OUT_OF_BOUNDS.search(last["text"]))
    )
    # The play's clock is the one it was snapped at, some six seconds before
    # the play clock started again.
    since = max(0, int(last["clock"]["value"]) - clock - 6)
    return runs, max(0, _PLAY_CLOCK - since) if runs else _PLAY_CLOCK


def _names(sides: Mapping[int, int], clubs: Mapping[int, Fields]) -> dict[str, int]:
    """The side each of a play's names for a club stands for."""
    names: dict[str, int] = {}
    for club, side in sides.items():
        record = clubs[club]
        abbrev: str = record["abbrev"]
        place = record.get("location", "")
        names[_GAMEBOOK.get(abbrev, abbrev)] = side
        names[place] = side
        names[f"{place} {record.get('name', '')}"] = side
    return names


def _timeouts(plays: Sequence[Fields], period: int, names: Mapping[str, int]) -> Pair:
    """How many each side has left this half, or of the two it gets in overtime. ESPN
    gives no count, but its text numbers each one, among them those lost to a failed
    challenge."""
    given = 2 if period == 5 else 3
    used = [0, 0]
    for play in plays:
        # Quarters 1 and 2, 3 and 4, then overtime.
        if (play["period"]["number"] - 1) // 2 != (period - 1) // 2:
            continue
        text = play["text"]
        for number, name in _TIMEOUT.findall(text):
            if (side_of := names.get(name)) is not None:
                used[side_of] = max(used[side_of], int(number))
        if lost := _LOST_CHALLENGE.search(text):
            # The sentence before can run into the name.
            found = [name for name in names if name and lost[1].endswith(name)]
            if found:
                side_of = names[max(found, key=len)]
                used[side_of] = max(used[side_of], int(lost[2]))
    return max(0, given - used[0]), max(0, given - used[1])


def _roles(play: Fields) -> dict[str, int]:
    """Each role's first player."""
    roles: dict[str, int] = {}
    for one in play.get("participants", ()):
        roles.setdefault(one["type"], one["athlete"])
    return roles


def _ruling(play: Fields) -> str:
    """What a play's text says was done on it, without the overturned ruling a
    reversed one gives first or the try a touchdown's ends with."""
    text = str(play["text"])
    if tried := _TRIED.search(text):
        text = text[: tried.start()]
    return text.rpartition("REVERSED")[2]


def _yards(play: Fields) -> int:
    """A play's yards as its text gives them, which a penalty after it leaves
    alone where the net figure counts it."""
    found = _GAIN.search(_ruling(play))
    if found is None:
        return int(play.get("statYardage") or 0)
    return int(found[1] or found[2] or 0)


def _sacked(play: Fields) -> bool:
    # One that ends in a fumble can come as the fumble, without who made the sack.
    return (
        play["type"]["id"] == SACK
        or "sackedBy" in _roles(play)
        or " sacked " in _ruling(play)
    )


def _intercepted(play: Fields) -> bool:
    return play["type"]["id"] in (INTERCEPTION, INTERCEPTION_TOUCHDOWN) or (
        # One fumbled back is filed as the fumble.
        play["type"]["id"] in _TURNOVERS and "INTERCEPTED" in play["text"]
    )


def _credits(play: Fields) -> Iterator[Credits]:
    """What a play gives the players on offense, the kickers, and one who returns a
    kick for a touchdown. A fumble or a lateral can split its yards another way."""
    kind, text = play["type"]["id"], play["text"]
    if kind == PENALTY or "No Play" in text:
        return
    roles = _roles(play)
    yards = _yards(play)
    if kind in _FIELD_GOALS and "kicker" in roles:
        _, counted_by, stats = field_goal(yards, int(kind == FIELD_GOAL))
        yield roles["kicker"], counted_by, dict(stats)
    elif _sacked(play):
        if "passer" in roles:
            yield roles["passer"], 64, {64: 1}
    elif "passer" in roles and kind not in (RUSH, RUSH_TOUCHDOWN):
        # A runner can also be listed as the passer on an illegal forward pass.
        caught = kind in (CATCH, PASS_TOUCHDOWN) or (
            kind in (OWN_FUMBLE, LOST_FUMBLE, FUMBLE_TOUCHDOWN)
            and "receiver" in roles
            # A passer can recover his own fumble and then throw the ball away.
            and " incomplete" not in _ruling(play)
        )
        scored = kind == PASS_TOUCHDOWN
        thrown = {0: 1}
        if caught:
            thrown |= {1: 1, 3: yards}
        if _intercepted(play):
            thrown[20] = 1
        if scored:
            thrown |= {4: 1, **dict(touchdown(PASSER, yards))}
        yield roles["passer"], 0, thrown
        if "receiver" in roles and caught:
            got = {58: 1, 53: 1, 42: yards}
            if scored:
                got |= {43: 1, **dict(touchdown(RECEIVER, yards))}
            yield roles["receiver"], 53, got
    elif "rusher" in roles:
        run = {23: 1, 24: yards}
        if kind == RUSH_TOUCHDOWN:
            run |= {25: 1, **dict(touchdown(RUNNER, yards))}
        yield roles["rusher"], 23, run
    if "fumbler" in roles:
        yield roles["fumbler"], 68, {68: 1, 72: int(kind in _TURNOVERS)}
    if kind in (KICKOFF_TOUCHDOWN, PUNT_TOUCHDOWN) and "scorer" in roles:
        counted = _RETURNED[kind]
        yield roles["scorer"], counted[0], dict.fromkeys(counted, 1)
    yield from _try_credits(text, roles)


def _try_credits(text: str, roles: Mapping[str, int]) -> Iterator[Credits]:
    """What the try gives, which ESPN adds to the touchdown's own entry."""
    if (tried := _TRIED.search(text)) is None:
        return
    good = not _FAILED.search(text, tried.start())
    if "patPasser" in roles or "patRusher" in roles:
        if good and "patRusher" in roles:
            yield roles["patRusher"], 26, {26: 1}
        elif good:
            yield roles["patPasser"], 19, {19: 1}
            if "patScorer" in roles:
                yield roles["patScorer"], 44, {44: 1}
    elif "patScorer" in roles:
        yield roles["patScorer"], 87, {87: 1, 86: int(good), 88: int(not good)}


def _defense_credits(
    play: Fields, defenses: Sequence[int], sides: Mapping[int, int]
) -> Iterator[Credits]:
    """What a play gives each side's defense, but for points and yards allowed."""
    kind, text = play["type"]["id"], play["text"]
    began = sides.get(play["start"].get("team"))
    ended = sides.get(play["end"].get("team"))
    if kind == PENALTY or "No Play" in text or began is None:
        return
    other = defenses[1 - began]
    if _sacked(play):
        yield other, 99, {99: 1}
    if _intercepted(play):
        yield other, 95, {95: 1}
    if kind in _BLOCKS:
        yield other, 97, {97: 1}
    if kind == SAFETY:
        yield other, 98, {98: 1}
    if kind in _TURNOVERS:
        if ended == 1 - began:
            yield other, 96, {96: 1}
        elif ended == began and _KICKED.search(text):
            yield defenses[began], 96, {96: 1}
    if kind in _RETURNED and play["scoringPlay"] and ended is not None:
        counted = _RETURNED[kind]
        yield defenses[ended], counted[0], dict.fromkeys(counted, 1)


def _line(stats: Mapping[int, float]) -> Counter[int]:
    # Counter's type allows only whole counts, and a few of ESPN's are fractional.
    return Counter(cast(Any, stats))


def _by_side(
    game: GameInput, stats: Mapping[int, Mapping[int, float]]
) -> tuple[dict[int, Line], dict[int, Line]]:
    home, away = game.sides
    return (
        {player: _line(stats[player]) for player in home if player in stats},
        {player: _line(stats[player]) for player in away if player in stats},
    )


def _lines(
    game: GameInput,
    moves: Sequence[Fields],
    stats: Mapping[int, Mapping[int, float]],
    sides: Mapping[int, int],
    now: datetime,
    waiting: Fields | None,
) -> tuple[tuple[dict[int, Line], dict[int, Line]], int | None]:
    """Each side's stat lines, with the credits of any play not yet in them,
    and the side whose lines hold a touchdown no play has shown. The credits of
    the play `waiting` stand in however old it is."""
    defenses = [one for side in game.sides if (one := defense(side)) is not None]
    given: defaultdict[tuple[int, int], list[tuple[bool, dict[int, int]]]] = (
        defaultdict(list)
    )
    # How often each side has gone up by a touchdown, whoever it went to.
    counted = [0, 0]
    best = 0, 0
    for play in moves:
        # A push leaves the time off the latest play.
        at = play.get("wallclock")
        fresh = (
            play is waiting
            or at is None
            or now - datetime.fromisoformat(at) < _LINES_BEHIND
        )
        for player, counted_by, credit in (
            *_credits(play),
            *_defense_credits(play, defenses, sides),
        ):
            given[player, counted_by].append((fresh, credit))
        if not play["scoringPlay"]:
            continue
        after = _after(play)
        for side in (0, 1):
            counted[side] += after[side] - best[side] >= 6
        best = max(best[0], after[0]), max(best[1], after[1])

    lines = _by_side(game, stats)
    unseen = None
    for side, team in enumerate(game.sides):
        found = lines[side]
        # A new touchdown brings its player a play that none here shows. One
        # taken back on review can linger in his line, but its play is here.
        ahead = any(
            line[stat] > sum(credit.get(stat, 0) for _, credit in shown)
            and line[counted_by] > len(shown)
            for player, line in found.items()
            for counted_by, stat in ((23, 25), (53, 43))
            for shown in (given.get((player, counted_by), ()),)
        )
        held = sum(line[25] + line[43] for line in found.values())
        if unseen is None and ahead and held > counted[side]:
            unseen = side
        for (player, counted_by), plays in given.items():
            if player not in team:
                continue
            line = _line(found.get(player, {}))
            # The newest plays are the ones a line can be behind by.
            for fresh, credit in plays[max(0, int(line[counted_by])) :]:
                if fresh:
                    line.update(credit)
            # A line can count a play before it has the touchdown scored on it.
            if plays[-1][0]:
                for stat in _TOUCHDOWNS:
                    if scored := sum(credit.get(stat, 0) for _, credit in plays):
                        line[stat] = max(line[stat], scored)
            if line:
                found[player] = line
    return lines, unseen
