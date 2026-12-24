"""Where an NFL game in progress stands, as the game model goes on from it, from
what the recorder kept.

A play, the score, and the players' stat lines can each reach ESPN's push some
seconds before the others. A score counts from the first of them to show it, and
a play's own credits stand in for a stat line that does not have them yet.
"""

import re
from collections import Counter, defaultdict
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any, cast

from fantasy_engine.nfl_model import (
    PASSER,
    RECEIVER,
    RUNNER,
    Line,
    Next,
    Snapshot,
    State,
    Team,
    defense,
    field_goal,
    touchdown,
)
from fantasy_state import LIVE, NFL_CLUB, LiveRecord, SqliteHistory

from .game_inputs import GameInput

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
BLOCKED_FIELD_GOAL = "18"
SAFETY = "20"
TIMEOUT = "21"
CATCH = "24"
INTERCEPTION = "26"
LOST_FUMBLE = "29"
INTERCEPTION_TOUCHDOWN = "36"
BLOCKED_FIELD_GOAL_TOUCHDOWN = "38"
FUMBLE_TOUCHDOWN = "39"
FIELD_GOAL = "59"
MISSED_FIELD_GOAL = "60"
HALFTIME = "65"
FINAL = "66"
PASS_TOUCHDOWN = "67"
RUSH_TOUCHDOWN = "68"
COIN_TOSS = "70"
OFFICIAL_TIMEOUT = "74"
TWO_MINUTE_WARNING = "75"
END_OF_REGULATION = "79"
SACK_LOST_FUMBLE = "80"

_STOPPAGES = frozenset(
    {
        END_PERIOD,
        TIMEOUT,
        HALFTIME,
        FINAL,
        COIN_TOSS,
        OFFICIAL_TIMEOUT,
        TWO_MINUTE_WARNING,
        END_OF_REGULATION,
    }
)
"""Entries in a game's plays where nobody moves the ball."""

_FIELD_GOALS = frozenset(
    {
        FIELD_GOAL,
        MISSED_FIELD_GOAL,
        BLOCKED_FIELD_GOAL,
        BLOCKED_FIELD_GOAL_TOUCHDOWN,
    }
)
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
_TRIED = re.compile(r"extra point|two-point| kick\)", re.IGNORECASE)
_FAILED = re.compile(r"no good|blocked|fail", re.IGNORECASE)
_OUT_OF_BOUNDS = re.compile(r"\bob at\b|out of bounds")

_GAIN = re.compile(r"for (-?\d+) yards?|for no gain|(\d+) yard field goal")

_PLAY_CLOCK = 40

_LINES_BEHIND = timedelta(minutes=2)
"""How long after a play its credits can stand in for a stat line. ESPN's lines
have them within seconds, and one that never does differs for good reason."""


@dataclass(frozen=True, slots=True)
class LiveStart:
    snapshot: Snapshot
    """Without a state where the game has not kicked off."""

    up_next: Next = Next.DOWN
    receives_second: int | None = None
    """The side that receives the second half's kickoff, 0 for home."""

    running: bool = False
    play_clock: int = _PLAY_CLOCK
    heard_at: datetime | None = None
    """When ESPN's push was last heard, whether or not it changed anything."""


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
    try:
        return _start(
            game,
            record,
            clubs=history.nfl_schedule(season=season, kind=NFL_CLUB, at=at),
            heard_at=None
            if heard is None
            else datetime.fromtimestamp(heard.finished_at, UTC),
            now=now,
        )
    except _Unknown as reason:
        return str(reason)


def _start(
    game: GameInput,
    record: LiveRecord,
    *,
    clubs: Mapping[int, Fields],
    heard_at: datetime | None,
    now: datetime,
) -> LiveStart:
    kickoff = game.game.kickoff
    state = record.state
    if state is None and kickoff is not None and now >= kickoff:
        raise _Unknown("it should have kicked off, and its live state was never read")
    plays = [play for _, play in sorted(record.plays.items())]
    moves = [play for play in plays if play["type"]["id"] not in _STOPPAGES]
    if state is None or state["status"] == "pre" or (not moves and _opening(state)):
        return LiveStart(_snapshot(game, None, 0, (0, 0), ({}, {})), heard_at=heard_at)

    sides = {game.game.home_team_id: 0, game.game.away_team_id: 1}
    shown = _shown(state, sides)
    if state["status"] == "post":
        if not state["type"].startswith("STATUS_FINAL"):
            raise _Unknown(f"ESPN gives its status as {state['type']}")
        over = State(0, shown[0] - shown[1], 15, 1, 10, 0, 0)
        recorded = _by_side(game, record.stats)
        return LiveStart(
            _snapshot(game, over, 0, shown, recorded), Next.NOTHING, heard_at=heard_at
        )
    if state["period"] > 4:
        raise _Unknown("it is in overtime")
    if not moves:
        raise _Unknown("none of its plays has been read")

    lines, touchdowns = _lines(game, moves, record.stats, sides, now)
    moment = _moment(moves, shown, touchdowns, sides)
    period, clock = _clock(state, moves[-1])
    seconds = 900 * (4 - period) + clock
    receives_second = _receives_second(moves, sides)
    break_due = period == 2 and clock == 0 and moment.up_next != Next.TRY
    if break_due or (period == 3 and moves[-1]["period"]["number"] < 3):
        if receives_second is None:
            raise _Unknown("who receives the second half's kickoff is not known")
        moment = _Moment(moment.score, Next.KICKOFF, 1 - receives_second)
        seconds, left = 1800, (3, 3)
    else:
        left = _timeouts(plays, period, game, clubs)

    side = moment.side
    running, play_clock = _running(plays, moves[-1], moment, seconds, clock)
    return LiveStart(
        _snapshot(
            game,
            State(
                seconds,
                moment.score[side] - moment.score[1 - side],
                *moment.spot,
                left[side],
                left[1 - side],
            ),
            side,
            moment.score,
            lines,
            _passers(moves, game),
        ),
        moment.up_next,
        receives_second,
        running,
        play_clock,
        heard_at,
    )


def _snapshot(
    game: GameInput,
    state: State | None,
    offense: int,
    score: Pair,
    recorded: tuple[Team, Team],
    recent_passers: tuple[tuple[int, ...], tuple[int, ...]] = ((), ()),
) -> Snapshot:
    return Snapshot(
        key=str(game.game.game_id),
        sides=game.sides,
        positions=game.positions,
        state=state,
        offense=None if state is None else offense,
        score=score,
        recorded=recorded,
        recent_passers=recent_passers,
    )


def _seconds(clock: str) -> int:
    minutes, _, seconds = clock.rpartition(":")
    return 60 * int(minutes or 0) + int(float(seconds))


def _opening(state: Fields) -> bool:
    return bool(state["period"] <= 1 and _seconds(state["clock"]) in (0, 900))


def _clock(state: Fields, last: Fields) -> tuple[int, int]:
    """The quarter, and its seconds left. The clock and the last play can each
    be ahead of the other, and time only runs down."""
    shown = state["period"], -_seconds(state["clock"])
    played = last["period"]["number"], -int(last["clock"]["value"])
    period, elapsed = max(shown, played)
    return period, -elapsed


def _receives_second(moves: Sequence[Fields], sides: Mapping[int, int]) -> int | None:
    """The side that kicked off the game, which receives the second half's."""
    first = next((play for play in moves if " kicks " in play["text"]), None)
    if first is None:
        return None
    # A later kickoff follows a score, which an opening one can only be.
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


def _moment(
    moves: Sequence[Fields], shown: Pair, touchdowns: Pair, sides: Mapping[int, int]
) -> _Moment:
    """What follows the last play. `touchdowns` counts, for each side, those in
    its stat lines that no play has shown."""
    # A penalty on a try, or before the kickoff after it, says nothing of the ball.
    index = len(moves) - 1
    while index and moves[index]["type"]["id"] == PENALTY and not _down(moves[index]):
        index -= 1
    last = moves[index]
    before = after = _after(last)
    if scored := last["scoringPlay"]:
        earlier = [_after(play) for play in moves[:index]]
        before = tuple(map(max, zip(*earlier))) if earlier else (0, 0)
    score = max(shown[0], after[0]), max(shown[1], after[1])
    if score == before and any(touchdowns):
        side = int(touchdowns[1] > touchdowns[0])
        score = before[0] + 6 * (side == 0), before[1] + 6 * (side == 1)

    gains = score[0] - before[0], score[1] - before[1]
    if gains == (0, 0):
        end = last["end"]
        side_now, down = sides.get(end.get("team")), _down(last)
        spot = end.get("yardsToEndzone", 0)
        if side_now is None or not 1 <= down <= 4 or not 1 <= spot <= 99:
            raise _Unknown("who has the ball, and where, is not known")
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


def _running(
    plays: Sequence[Fields], last: Fields, moment: _Moment, seconds: int, clock: int
) -> tuple[bool, int]:
    """Whether the clock runs before the next snap, and the play clock left."""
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


def _timeouts(
    plays: Sequence[Fields],
    period: int,
    game: GameInput,
    clubs: Mapping[int, Fields],
) -> Pair:
    """How many each side has left this half. ESPN gives no count, but its text
    numbers each one, among them those lost to a failed challenge."""
    names = {}
    for side, club in enumerate((game.game.home_team_id, game.game.away_team_id)):
        record = clubs[club]
        place = record.get("location", "")
        names[_GAMEBOOK.get(record["abbrev"], record["abbrev"])] = side
        names[place] = side
        names[f"{place} {record.get('name', '')}"] = side
    used = [0, 0]
    for play in plays:
        if (play["period"]["number"] > 2) != (period > 2):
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
    return max(0, 3 - used[0]), max(0, 3 - used[1])


def _roles(play: Fields) -> dict[str, int]:
    """Each role's first player."""
    roles: dict[str, int] = {}
    for one in play.get("participants", ()):
        roles.setdefault(one["type"], one["athlete"])
    return roles


def _passers(
    moves: Sequence[Fields], game: GameInput
) -> tuple[tuple[int, ...], tuple[int, ...]]:
    thrown: tuple[list[int], list[int]] = ([], [])
    for play in moves:
        for player, counted_by, _ in _credits(play):
            if counted_by == 0:
                for side, lines in enumerate(game.sides):
                    if player in lines:
                        thrown[side].append(player)
    return tuple(thrown[0][-3:]), tuple(thrown[1][-3:])


def _yards(play: Fields) -> int:
    """A play's yards as its text gives them, which a penalty after it leaves
    alone where the net figure counts it."""
    found = _GAIN.search(play["text"].rpartition("REVERSED")[2])
    if found is None:
        return int(play.get("statYardage") or 0)
    return int(found[1] or found[2] or 0)


def _credits(play: Fields) -> Iterator[Credits]:
    """What a play gives the players on offense and the kickers in it. A fumble
    or a lateral can split its yards another way."""
    kind, text = play["type"]["id"], play["text"]
    if kind == PENALTY or "No Play" in text:
        return
    roles = _roles(play)
    yards = _yards(play)
    if kind in _FIELD_GOALS and "kicker" in roles:
        _, counted_by, stats = field_goal(yards, int(kind == FIELD_GOAL))
        yield roles["kicker"], counted_by, dict(stats)
    elif kind == SACK or "sackedBy" in roles:
        if "passer" in roles:
            yield roles["passer"], 64, {64: 1}
    elif "passer" in roles:
        caught = kind in (CATCH, PASS_TOUCHDOWN) or (
            kind in (OWN_FUMBLE, LOST_FUMBLE, FUMBLE_TOUCHDOWN) and "receiver" in roles
        )
        scored = kind == PASS_TOUCHDOWN
        thrown = {0: 1}
        if caught:
            thrown |= {1: 1, 3: yards}
        if kind in (INTERCEPTION, INTERCEPTION_TOUCHDOWN):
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


def _defense_credits(play: Fields, dst: int) -> Iterator[Credits]:
    """What a play gives the defense, before the points and yards it allows."""
    kind = play["type"]["id"]
    if "No Play" in play["text"]:
        return
    if kind in (SACK, SACK_LOST_FUMBLE):
        yield dst, 99, {99: 1}
    if kind in (INTERCEPTION, INTERCEPTION_TOUCHDOWN):
        yield dst, 95, {95: 1}
    if kind in (LOST_FUMBLE, SACK_LOST_FUMBLE, FUMBLE_TOUCHDOWN):
        yield dst, 96, {96: 1}
    if kind == SAFETY:
        yield dst, 98, {98: 1}
    if kind == INTERCEPTION_TOUCHDOWN:
        yield dst, 103, {103: 1, 94: 1, 105: 1}
    if kind == FUMBLE_TOUCHDOWN:
        yield dst, 104, {104: 1, 94: 1, 105: 1}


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
) -> tuple[tuple[dict[int, Line], dict[int, Line]], Pair]:
    """Each side's stat lines, with the credits of any play not yet in them,
    and how many touchdowns they hold that no play has shown."""
    defenses = [defense(side) for side in game.sides]
    given: defaultdict[tuple[int, int], list[tuple[bool, dict[int, int]]]] = (
        defaultdict(list)
    )
    for play in moves:
        # A push leaves the time off the latest play.
        at = play.get("wallclock")
        fresh = at is None or now - datetime.fromisoformat(at) < _LINES_BEHIND
        credits = [*_credits(play)]
        offense = sides.get(play["start"].get("team"))
        if offense is not None and (dst := defenses[1 - offense]) is not None:
            credits += _defense_credits(play, dst)
        for player, counted_by, credit in credits:
            given[player, counted_by].append((fresh, credit))
    lines = _by_side(game, stats)
    unseen = [0, 0]
    for side, team in enumerate(game.sides):
        found = lines[side]
        shown = 0
        for (player, counted_by), plays in given.items():
            if player not in team:
                continue
            line = _line(found.get(player, {}))
            scored = Counter[int]()
            for _, credit in plays:
                scored.update({stat: credit.get(stat, 0) for stat in _TOUCHDOWNS})
            shown += scored[25] + scored[43]
            # The newest plays are the ones a line can be behind by.
            for fresh, credit in plays[max(0, int(line[counted_by])) :]:
                if fresh:
                    line.update(credit)
            if plays[-1][0]:
                line |= +scored
            if line:
                found[player] = line
        held = sum(line[25] + line[43] for line in found.values())
        unseen[side] = max(0, int(held) - shown)
    return lines, (unseen[0], unseen[1])
