"""A game gone on from the wrong moment, or with a score missed or counted twice,
still gives a forecast that looks plausible."""

import json
from collections.abc import Iterable, Mapping
from dataclasses import replace
from datetime import datetime, timedelta
from typing import Any

import pytest
from fantasy_data import live_starts, parse_live_games
from fantasy_data.live_starts import LiveStart, live_start
from fantasy_engine.nfl_model import Next, Opportunity, Overtime, State
from fantasy_state import (
    LIVE,
    NFL_CLUB,
    WEEK,
    Fact,
    LiveRecord,
    SqliteHistory,
)
from jsonpatch import apply_patch
from test_game_inputs import (
    BEFORE,
    EARLY,
    PERIOD,
    SEASON,
    defense,
    details,
    history,
    keep,
    line,
    read,
    scheduled,
)
from test_live_games import RECORDED

__all__ = ("history",)

GAME, HOME, AWAY = 101, 1, 2
QB, RB, WR, K = (HOME * 10 + n for n in (1, 2, 3, 4))
AWAY_QB = AWAY * 10 + 1
NOW = EARLY + timedelta(minutes=30)


def spot(team: int, down: int, to_go: int, yards: int) -> dict[str, int]:
    return {"team": team, "down": down, "distance": to_go, "yardsToEndzone": yards}


def play(
    number: int,
    kind: str,
    text: str,
    end: Mapping[str, int],
    *,
    score: tuple[int, int] = (0, 0),
    scoring: bool = False,
    at: datetime = NOW,
    period: int = 1,
    clock: int = 600,
    team: int = HOME,
    game: int = GAME,
    down: int = 1,
    drive: int | None = None,
    distance: int = 10,
    yards: int = 0,
    from_goal: int | None = None,
    roles: Mapping[str, int] | None = None,
) -> Fact:
    fields: dict[str, Any] = {
        "type": {"id": kind},
        "text": text,
        "period": {"number": period},
        "clock": {"value": clock},
        "homeScore": score[0],
        "awayScore": score[1],
        "scoringPlay": scoring,
        "statYardage": yards,
        "start": {"team": team, "distance": distance, "down": down},
        "end": dict(end),
        "wallclock": at.isoformat(),
        "participants": [
            {"type": role, "athlete": player, "order": 1}
            for role, player in (roles or {}).items()
        ],
    }
    if from_goal is not None:
        fields["start"]["yardsToEndzone"] = from_goal
    if drive is not None:
        fields["drive"] = drive
    key = (SEASON, game, int(f"{game}{number}"))
    return Fact("plays", key, (json.dumps(fields), None))


def state(
    score: tuple[int, int] = (0, 0),
    *,
    status: str = "in",
    kind: str = "STATUS_IN_PROGRESS",
    period: int = 1,
    clock: str = "9:55",
) -> Fact:
    competitors = [
        {"id": club, "score": float(points)}
        for club, points in zip((HOME, AWAY), score, strict=True)
    ]
    record = {
        "status": status,
        "type": kind,
        "period": period,
        "clock": clock,
        "competitors": competitors,
    }
    return Fact("live_games", (SEASON, GAME), (json.dumps(record),))


def stats(player: int, line: Mapping[int, float], *, game: int = GAME) -> Fact:
    return Fact("live_stats", (SEASON, game, player), (json.dumps(line),))


KICKOFF = play(1, "53", "A kicks 65 yards.", spot(HOME, 1, 10, 65), team=AWAY)
RUN = play(
    2,
    "5",
    "B up the middle.",
    spot(HOME, 2, 6, 61),
    yards=4,
    roles={"rusher": RB},
    clock=595,
)
LATER = play(3, "5", "B.", spot(HOME, 2, 6, 61), period=5, clock=580)
RETURNED = play(4, "53", "E kicks 65 yards.", spot(AWAY, 1, 10, 70), score=(7, 0))
SCORED = "C pass to D for 61 yards, TOUCHDOWN."
KICKED = f"{SCORED} E extra point is GOOD."


def touchdown(text: str = SCORED, score: int = 6, at: datetime = NOW) -> Fact:
    return play(
        3,
        "67",
        text,
        spot(HOME, -1, 10, 0),
        score=(score, 0),
        scoring=True,
        yards=61,
        at=at,
        roles={"passer": QB, "receiver": WR, "patScorer": K},
    )


CARRY = {"rusher": RB}
SIX: dict[str, Any] = {"score": (7, 0), "scoring": True}


def start(
    history: SqliteHistory, facts: Iterable[Fact], now: datetime = NOW
) -> LiveStart | str:
    keep(history, now, *facts, source=LIVE)
    return live_start(history, read(history, now)[GAME], season=SEASON, now=now)


def started(
    history: SqliteHistory, *facts: Fact, now: datetime = NOW
) -> tuple[LiveStart, State]:
    found = start(history, facts, now)
    assert isinstance(found, LiveStart), found
    assert found.snapshot.state is not None
    return found, found.snapshot.state


def test_the_next_down_comes_from_the_last_play(history: SqliteHistory) -> None:
    found, now = started(history, state(), KICKOFF, RUN)
    assert (found.up_next, found.snapshot.offense) == (Next.DOWN, 0)
    assert now == State(3600 - 305, 0, 61, 2, 6, 3, 3)
    assert found.receives_second == 1
    assert found.running
    assert found.heard_at == NOW


def test_hearing_that_nothing_changed_gives_an_equal_start(
    history: SqliteHistory,
) -> None:
    found, _ = started(history, state(), KICKOFF, RUN)
    later, _ = started(history, now=NOW + timedelta(seconds=30))
    assert later.heard_at != found.heard_at
    assert later == found


@pytest.mark.parametrize(
    ("last", "score", "side", "up_next", "yards"),
    [
        (("52", "Punt.", spot(AWAY, 1, 10, 80)), (0, 0), 1, Next.DOWN, 80),
        (("26", "INTERCEPTED.", spot(AWAY, 1, 10, 30)), (0, 0), 1, Next.DOWN, 30),
        (("59", "Good.", spot(HOME, -1, 10, 0)), (3, 0), 0, Next.KICKOFF, None),
        (("67", SCORED, spot(HOME, -1, 10, 0)), (6, 0), 0, Next.TRY, None),
        (("67", KICKED, spot(HOME, -1, 10, 0)), (7, 0), 0, Next.KICKOFF, None),
        (
            ("68", f"{SCORED} E extra point is No Good.", spot(HOME, -1, 10, 0)),
            (6, 0),
            0,
            Next.KICKOFF,
            None,
        ),
        (("36", SCORED, spot(AWAY, -1, 10, 0)), (0, 6), 1, Next.TRY, None),
        (("20", "SAFETY.", spot(HOME, -1, 10, 100)), (0, 2), 1, Next.DOWN, 65),
    ],
)
def test_a_change_of_possession_or_a_score_sets_who_goes_on(
    history: SqliteHistory,
    last: tuple[str, str, dict[str, int]],
    score: tuple[int, int],
    side: int,
    up_next: Next,
    yards: int | None,
) -> None:
    final = play(3, *last, score=score, scoring=any(score))
    found, now = started(history, state(score), KICKOFF, RUN, final)
    assert (found.up_next, found.snapshot.offense) == (up_next, side)
    assert now.margin == score[side] - score[1 - side]
    assert yards is None or now.yardline == yards
    assert not found.running


@pytest.mark.parametrize(
    "signs",
    [
        (state(), touchdown()),
        (state((6, 0)),),
        (state(), stats(QB, {0: 1, 4: 1}), stats(WR, {53: 1, 43: 1})),
        (state((6, 0)), touchdown(), stats(WR, {53: 1, 43: 1, 42: 61, 58: 1})),
    ],
    ids=["the play", "the score", "a stat line", "all of them"],
)
def test_a_touchdown_counts_once_from_its_first_sign(
    history: SqliteHistory, signs: tuple[Fact, ...]
) -> None:
    found, now = started(history, KICKOFF, RUN, *signs)
    assert found.up_next == Next.TRY
    assert found.snapshot.score == (6, 0)
    assert now.margin == 6
    if len(signs) != 1:
        assert found.snapshot.recorded[0][WR][43] == 1
        assert found.snapshot.recorded[0][QB][4] == 1


@pytest.mark.parametrize(
    ("score", "period", "clock", "kind", "end"),
    [
        ((20, 10), 4, 148, "24", spot(AWAY, 3, 1, 65)),
        ((20, 19), 4, 120, "5", spot(HOME, 3, 8, 69)),
        ((10, 7), 2, 117, "3", spot(AWAY, 2, 10, 80)),
    ],
)
def test_a_play_first_pushed_as_0_0_is_no_score(
    history: SqliteHistory,
    score: tuple[int, int],
    period: int,
    clock: int,
    kind: str,
    end: dict[str, int],
) -> None:
    when: dict[str, Any] = {"period": period, "team": end["team"]}
    before = play(3, "5", "B.", end, score=score, clock=clock + 30, **when)
    pushed = play(4, kind, "B.", end, clock=clock, **when)
    shown: dict[str, Any] = {
        "period": period,
        "clock": f"{clock // 60}:{clock % 60:02d}",
    }
    found, now = started(history, state(score, **shown), KICKOFF, before, pushed)
    side = int(end["team"] == AWAY)
    assert (found.up_next, found.snapshot.offense) == (Next.DOWN, side)
    assert found.snapshot.score == score
    assert (now.yardline, now.down, now.distance) == (
        end["yardsToEndzone"],
        end["down"],
        end["distance"],
    )

    # A field goal that shows in the score before its own play.
    found, _ = started(history, state((score[0] + 3, score[1]), **shown))
    assert (found.up_next, found.snapshot.offense) == (Next.KICKOFF, 0)


def test_points_taken_back_stay_gone_when_a_play_is_pushed_as_0_0(
    history: SqliteHistory,
) -> None:
    good = play(3, "59", "Good.", spot(HOME, -1, 0, 0), score=(10, 10), scoring=True)
    pushed = play(4, "5", "B.", spot(HOME, 1, 2, 2))
    found, _ = started(history, state((7, 10)), KICKOFF, good, pushed)
    assert (found.up_next, found.snapshot.score) == (Next.DOWN, (7, 10))


def test_a_score_counts_at_once_after_the_first_points_were_taken_back(
    history: SqliteHistory,
) -> None:
    good = play(3, "59", "Good.", spot(HOME, -1, 0, 0), score=(3, 0), scoring=True)
    downs = [play(n, "5", "B.", spot(HOME, 2, 2, 2)) for n in (4, 5)]
    found, _ = started(history, state(), KICKOFF, good, *downs)
    assert (found.up_next, found.snapshot.score) == (Next.DOWN, (0, 0))
    found, _ = started(history, state((3, 0)))
    assert (found.up_next, found.snapshot.score) == (Next.KICKOFF, (3, 0))


def test_a_play_that_lost_its_points_gives_none(history: SqliteHistory) -> None:
    taken = "E 26 yard field goal is GOOD, NULLIFIED by Penalty. No Play."
    before = play(
        2, "59", "Good.", spot(AWAY, -1, 10, 0), score=(7, 10), scoring=True, period=2
    )
    kick = play(3, "8", taken, spot(HOME, 4, 1, 4), score=(10, 10), period=3)
    found, now = started(history, state((7, 10), period=3, clock="3:58"), before, kick)
    assert (found.up_next, found.snapshot.score) == (Next.DOWN, (7, 10))
    assert (now.margin, now.down, now.yardline) == (-3, 4, 4)

    scored = play(
        5,
        "68",
        "B left end for 1 yard, TOUCHDOWN.",
        spot(HOME, -1, 10, 0),
        score=(13, 10),
        scoring=True,
        period=3,
        clock=238,
    )
    found, _ = started(history, scored)
    assert (found.up_next, found.snapshot.score) == (Next.TRY, (13, 10))


def test_a_touchdown_taken_back_does_not_hide_the_next_one(
    history: SqliteHistory,
) -> None:
    text = "B, TOUCHDOWN NULLIFIED. No Play."
    taken = play(3, "8", text, spot(HOME, 1, 9, 9), score=(6, 0))
    found, _ = started(
        history, state(), KICKOFF, RUN, taken, stats(WR, {53: 1, 42: 9, 43: 1})
    )
    assert (found.up_next, found.snapshot.score) == (Next.TRY, (6, 0))


@pytest.mark.parametrize(
    ("kind", "text", "snapped", "left", "taken"),
    [
        ("60", "E 50 yard field goal is No Good, Hit Right Upright.", 32, 68, 60),
        ("60", "E 28 yard field goal is No Good, Wide Left.", 10, 90, 80),
        ("18", "E 43 yard field goal is BLOCKED (F).", 25, 75, 67),
        (
            "18",
            "E 26 yard field goal is BLOCKED, RECOVERED by C2-F at C2 2. F to C2 9.",
            8,
            92,
            91,
        ),
        (
            "18",
            "E 47 yard field goal is BLOCKED (F), recovered by C1-G at C2 35.",
            29,
            71,
            65,
        ),
        ("18", "E 43 yard field goal is BLOCKED (F).", 25, 40, 40),
    ],
)
def test_a_missed_field_goal_is_taken_over_where_it_was_kicked(
    history: SqliteHistory, kind: str, text: str, snapped: int, left: int, taken: int
) -> None:
    kick = play(3, kind, text, spot(AWAY, 1, 10, left), down=4, from_goal=snapped)
    found, now = started(history, state(), KICKOFF, kick)
    assert (found.up_next, found.snapshot.offense) == (Next.DOWN, 1)
    assert (now.yardline, now.down, now.distance) == (taken, 1, 10)


def test_points_from_the_plays_stand_while_the_games_own_score_is_old(
    history: SqliteHistory,
) -> None:
    found, _ = started(history, state(), KICKOFF, touchdown(KICKED, 7), RETURNED)
    assert (found.up_next, found.snapshot.score) == (Next.DOWN, (7, 0))


def test_a_touchdown_lacking_its_try_does_not_take_the_next_ones(
    history: SqliteHistory,
) -> None:
    answer = play(
        5, "67", SCORED, spot(AWAY, -1, 10, 0), score=(7, 6), scoring=True, team=AWAY
    )
    found, _ = started(history, state((7, 6)), KICKOFF, touchdown(), RETURNED, answer)
    assert (found.up_next, found.snapshot.offense) == (Next.TRY, 1)
    assert found.snapshot.score == (7, 6)


@pytest.mark.parametrize(("snapped", "left"), [(164, 164), (126, 59)])
def test_a_game_clock_no_play_could_have_run_down_to_is_passed_over(
    history: SqliteHistory, snapped: int, left: int
) -> None:
    last = play(3, "5", "B.", spot(HOME, 2, 7, 25), period=3, clock=snapped)
    _, now = started(history, state(period=3, clock="0:59"), KICKOFF, last)
    assert now.seconds == 900 + left


def test_the_kickoff_after_a_score_ends_it(history: SqliteHistory) -> None:
    penalty = play(
        5, "8", "PENALTY, before the snap.", spot(AWAY, 1, 15, 75), score=(7, 0)
    )
    # The touchdown's own entry can still lack its try.
    found, now = started(history, state((7, 0)), KICKOFF, touchdown(), RETURNED)
    assert (found.up_next, found.snapshot.offense, now.margin) == (Next.DOWN, 1, -7)
    found, now = started(history, penalty)
    assert (now.yardline, now.distance) == (75, 15)


def test_a_penalty_before_the_kickoff_leaves_it_pending(
    history: SqliteHistory,
) -> None:
    penalty = play(4, "8", "PENALTY, no play.", spot(HOME, -1, 0, 0), score=(6, 0))
    found, _ = started(history, state((8, 0)), KICKOFF, touchdown(), penalty)
    assert (found.up_next, found.snapshot.score) == (Next.KICKOFF, (8, 0))


@pytest.mark.parametrize(
    ("shown", "score", "carries"),
    [
        # Filed as a fumble, so no play here gives the run its touchdown.
        (play(3, "9", "B, TOUCHDOWN.", spot(HOME, -1, 10, 0), **SIX), (7, 0), 2),
        # Taken back on review, with the stat line yet to follow.
        (play(3, "5", "REVERSED. B.", spot(HOME, 1, 1, 1), roles=CARRY), (0, 0), 2),
    ],
    ids=["under another play type", "taken back"],
)
def test_a_touchdown_in_a_stat_line_is_not_always_a_new_one(
    history: SqliteHistory, shown: Fact, score: tuple[int, int], carries: int
) -> None:
    after = play(4, "5", "B.", spot(HOME, 2, 1, 1), score=score, roles=CARRY)
    line = stats(RB, {23: carries + 1, 25: 1})
    found, _ = started(history, state(score), KICKOFF, RUN, shown, after, line)
    assert (found.up_next, found.snapshot.score) == (Next.DOWN, score)


def test_a_play_stands_in_for_a_stat_line_until_espn_has_it(
    history: SqliteHistory,
) -> None:
    before = {53: 2, 58: 3, 42: 15}
    found, _ = started(
        history,
        state((7, 0)),
        KICKOFF,
        play(
            2,
            "24",
            "C pass to D.",
            spot(HOME, 1, 10, 65),
            yards=5,
            roles={"passer": QB, "receiver": WR},
        ),
        touchdown(KICKED, 7),
        stats(WR, {53: 1, 58: 1, 42: 5}),
        stats(QB, {0: 1, 1: 1, 3: 5}),
    )
    home = found.snapshot.recorded[0]
    assert {k: home[WR][k] for k in (53, 58, 42, 43, 46)} == {
        53: 2,
        58: 2,
        42: 66,
        43: 1,
        46: 1,
    }
    assert (home[QB][0], home[QB][3], home[QB][4]) == (2, 66, 1)
    assert (home[K][86], home[K][87]) == (1, 1)

    espn = {53: 2, 58: 2, 42: 64, 43: 1}
    found, _ = started(history, stats(WR, espn))
    assert found.snapshot.recorded[0][WR] == espn

    # However late it is, the last play still stands in.
    late = NOW + timedelta(minutes=5)
    found, _ = started(history, stats(WR, before), stats(QB, {}), now=late)
    assert found.snapshot.recorded[0][WR][43] == 1
    assert found.snapshot.recorded[0][QB][4] == 1

    flag = play(4, "8", "PENALTY, no play.", spot(HOME, -1, 0, 0), score=(7, 0))
    found, _ = started(history, flag, now=late)
    assert found.snapshot.recorded[0][WR][43] == 1

    # Once the game has gone on, a line that still differs is ESPN's answer.
    kicked = play(5, "53", "E kicks 65 yards.", spot(AWAY, 1, 10, 70), score=(7, 0))
    found, _ = started(history, kicked, now=late)
    assert found.snapshot.recorded[0][WR] == before
    assert found.snapshot.recorded[0][QB] == {}


DST, AWAY_DST = defense(HOME), defense(AWAY)


@pytest.mark.parametrize(
    ("last", "credited"),
    [
        (
            play(3, "26", "INTERCEPTED.", spot(AWAY, 1, 10, 30), roles={"passer": QB}),
            {QB: {20: 1}, AWAY_DST: {95: 1}},
        ),
        (
            play(
                3,
                "29",
                "B for 5 yards. FUMBLES.",
                spot(AWAY, 1, 10, 30),
                roles={"rusher": RB, "fumbler": RB},
            ),
            {RB: {24: 5, 68: 1, 72: 1}, AWAY_DST: {96: 1}},
        ),
        (
            play(3, "29", "E punts. FUMBLES.", spot(HOME, 1, 10, 30)),
            {DST: {96: 1}, AWAY_DST: {96: 0}},
        ),
        (
            play(
                3,
                "9",
                "C sacked. FUMBLES.",
                spot(HOME, 2, 15, 70),
                roles={"passer": QB, "sackedBy": 99, "fumbler": QB},
            ),
            {QB: {64: 1, 72: 0}, AWAY_DST: {99: 1}},
        ),
        (
            play(
                3,
                "80",
                "C sacked. FUMBLES. TOUCHDOWN.",
                spot(AWAY, -1, 10, 0),
                score=(0, 6),
                scoring=True,
                roles={"passer": QB, "sackedBy": 99},
            ),
            {AWAY_DST: {99: 1, 96: 1, 104: 1, 94: 1}},
        ),
    ],
    ids=["interception", "fumble", "muffed return", "sack kept", "strip and score"],
)
def test_a_turnover_or_sack_is_credited_to_both_sides(
    history: SqliteHistory, last: Fact, credited: Mapping[int, Mapping[int, int]]
) -> None:
    score = json.loads(last.values[0])["awayScore"]
    found, _ = started(history, state((0, score)), KICKOFF, last)
    lines = {**found.snapshot.recorded[0], **found.snapshot.recorded[1]}
    for player, expected in credited.items():
        assert {k: lines.get(player, {}).get(k, 0) for k in expected} == expected


@pytest.mark.parametrize(
    ("first", "roles", "credited"),
    [
        (
            "C sacked at C1 49 for -3 yards. FUMBLES, and recovers at 50.",
            {"passer": QB, "fumbler": QB},
            {QB: {0: 1, 1: 1, 3: 25}, WR: {53: 1, 42: 25}},
        ),
        (
            "C to C1 28 for -5 yards. FUMBLES. C pass incomplete short left to D.",
            {"passer": QB, "fumbler": QB, "receiver": WR},
            {QB: {0: 2, 1: 1, 3: 25}, WR: {53: 1, 42: 25}},
        ),
    ],
    ids=["a sack", "an incompletion"],
)
def test_a_recovered_fumble_does_not_count_the_next_catch_twice(
    history: SqliteHistory,
    first: str,
    roles: dict[str, int],
    credited: Mapping[int, Mapping[int, int]],
) -> None:
    earlier = NOW - timedelta(minutes=10)
    found, _ = started(
        history,
        state(),
        KICKOFF,
        play(2, "9", first, spot(HOME, 2, 13, 61), at=earlier, roles=roles),
        play(
            3,
            "24",
            "C pass to D for 25 yards.",
            spot(HOME, 1, 10, 36),
            roles={"passer": QB, "receiver": WR},
        ),
        *(stats(player, given) for player, given in credited.items()),
    )
    for player, given in credited.items():
        mine = found.snapshot.recorded[0][player]
        assert {stat: mine[stat] for stat in given} == given


def test_the_last_catch_of_a_half_is_not_added_to_a_line_short_of_an_older_one(
    history: SqliteHistory,
) -> None:
    roles = {"passer": QB, "receiver": WR}
    caught = [
        play(
            number,
            "24",
            f"C pass to D for {yards} yards.",
            spot(HOME, 1, 10, 40),
            at=NOW - timedelta(minutes=5),
            period=2,
            clock=20,
            yards=yards,
            roles=roles,
        )
        for number, yards in ((2, 4), (3, 30))
    ]
    ended = play(4, "65", "End of half.", {}, period=2, clock=0)
    line = {53: 1, 42: 30}
    found, _ = started(
        history, state(**HALFTIME), KICKOFF, *caught, ended, stats(WR, line)
    )
    assert found.snapshot.recorded[0][WR] == line


def test_a_failed_two_point_pass_leaves_the_touchdowns_catch(
    history: SqliteHistory,
) -> None:
    text = (
        "C pass to D for 9 yards. FUMBLES, RECOVERED by C2-F at C1 20. F for 20 yards,"
        " TOUCHDOWN. TWO-POINT CONVERSION ATTEMPT. F pass to G is incomplete."
    )
    scored = play(
        3,
        "39",
        text,
        spot(AWAY, -1, 10, 0),
        score=(0, 6),
        scoring=True,
        roles={"passer": QB, "receiver": WR, "fumbler": WR},
    )
    found, _ = started(history, state((0, 6)), KICKOFF, scored)
    assert found.snapshot.recorded[0][WR][53] == 1


def test_yards_lost_stay_in_the_line(history: SqliteHistory) -> None:
    line = {23: 1, 24: -4}
    found, _ = started(history, state(), KICKOFF, RUN, stats(RB, line))
    assert found.snapshot.recorded[0][RB] == line


def club(number: int, abbrev: str, location: str, name: str) -> Fact:
    record = {
        "id": number,
        "abbrev": abbrev,
        "byeWeek": 5,
        "location": location,
        "name": name,
    }
    return Fact("nfl_schedule", (SEASON, NFL_CLUB, number), (json.dumps(record),))


def test_timeouts_are_counted_by_half_with_lost_challenges(
    history: SqliteHistory,
) -> None:
    keep(history, NOW, club(HOME, "BAL", "Baltimore", "Ravens"))
    keep(history, NOW, club(AWAY, "NYJ", "New York", "Jets"))
    challenge = (
        "B for 4 yards.New York Jets challenged the first down ruling, and the play"
        " was Upheld. The ruling on the field stands. (Timeout #2.)"
    )
    facts = [
        KICKOFF,
        play(2, "21", "Timeout #1 by BLT at 09:58.", spot(HOME, 1, 10, 65)),
        play(3, "5", challenge, spot(HOME, 2, 6, 61), roles={"rusher": RB}),
    ]
    _, now = started(history, state(), *facts)
    assert (now.own_timeouts, now.other_timeouts) == (2, 1)
    again = play(9, "5", "B.", spot(HOME, 2, 6, 61), period=3, roles={"rusher": RB})
    _, now = started(history, state(period=3), again)
    assert (now.own_timeouts, now.other_timeouts) == (3, 3)


HALFTIME: dict[str, Any] = {"kind": "STATUS_HALFTIME", "period": 2, "clock": "0:00"}


@pytest.mark.parametrize("shown", [HALFTIME, {"period": 3, "clock": "15:00"}])
def test_halftime_waits_for_the_side_that_kicked_off_first(
    history: SqliteHistory, shown: dict[str, Any]
) -> None:
    kneel = play(3, "5", "Kneels.", spot(HOME, 2, 11, 80), period=2, clock=20)
    found, now = started(history, state(**shown), KICKOFF, kneel)
    assert (found.up_next, found.snapshot.offense) == (Next.KICKOFF, 0)
    assert (now.seconds, now.own_timeouts, now.other_timeouts) == (1800, 3, 3)


def test_a_try_left_as_the_half_runs_out_comes_first(history: SqliteHistory) -> None:
    last: dict[str, Any] = {"period": 2, "clock": 0, "score": (6, 0), "scoring": True}
    scored = play(3, "67", SCORED, spot(HOME, -1, 10, 0), **last)
    found, now = started(
        history, state((6, 0), period=2, clock="0:00"), KICKOFF, scored
    )
    assert (found.up_next, now.seconds) == (Next.TRY, 1800)


@pytest.mark.parametrize(
    ("period", "score", "on", "where", "clock", "up_next"),
    [
        (2, (7, 0), "NYJ", "at B 40", 4, Next.UNTIMED),
        (4, (0, 3), "NYJ", "at B 40", 4, Next.UNTIMED),
        (4, (0, 3), "BLT", "at B 40", 4, None),
        (4, (3, 0), "NYJ", "at B 40", 4, None),
        (4, (0, 3), "NYJ", "between downs", 4, None),
        (4, (0, 3), "NYJ", "at B 40", 25, None),
    ],
    ids=[
        "first half",
        "trailing late",
        "foul by the offense",
        "already won",
        "after the whistle",
        "a later play to come",
    ],
)
def test_a_foul_by_the_defense_as_time_runs_out_gives_another_down(
    history: SqliteHistory,
    period: int,
    score: tuple[int, int],
    on: str,
    where: str,
    clock: int,
    up_next: Next | None,
) -> None:
    keep(history, NOW, club(HOME, "BAL", "Baltimore", "Ravens"))
    keep(history, NOW, club(AWAY, "NYJ", "New York", "Jets"))
    text = f"Incomplete. PENALTY on {on}-X.Y, Offside, 5 yards, enforced {where}."
    before = play(3, "5", "B.", spot(HOME, 2, 6, 61), score=score, period=period)
    flag = play(
        4, "8", text, spot(HOME, 2, 1, 35), score=score, period=period, clock=clock
    )
    shown = state(score, period=period, clock="0:00")
    found = start(history, (shown, KICKOFF, before, flag))
    if up_next is None:
        assert isinstance(found, str)
        return
    assert isinstance(found, LiveStart) and found.snapshot.state is not None
    assert found.up_next == up_next
    now = found.snapshot.state
    assert (now.seconds, now.yardline, now.down) == (1800 * (period == 2), 35, 2)


def test_a_kick_as_time_runs_out_is_the_last_play(history: SqliteHistory) -> None:
    last: dict[str, Any] = {"period": 4, "clock": 0, "score": (3, 0), "scoring": True}
    kick = play(3, "59", "E kicks it.", spot(HOME, -1, 10, 0), **last)
    found, now = started(history, state((3, 0), period=4, clock="0:00"), RUN, kick)
    assert (found.up_next, now.seconds, now.margin) == (Next.KICKOFF, 0, 3)


def test_overtime_is_level_until_its_kickoff(history: SqliteHistory) -> None:
    shown = state(period=5, clock="10:00")
    _, now = started(history, shown, KICKOFF, RUN)
    assert (now.seconds, now.margin, now.overtime) == (0, 0, None)
    flag = extra(9, "8", "PENALTY on B, offside.", spot(HOME, -1, 0, 0), team=AWAY)
    _, now = started(history, flag)
    assert (now.seconds, now.margin, now.overtime) == (0, 0, None)


def extra(number: int, kind: str, text: str, end: dict[str, int], **more: Any) -> Fact:
    return play(number, kind, text, end, period=5, clock=600 - 10 * number, **more)


KICKS = extra(10, "53", "A kicks 65 yards.", spot(HOME, 1, 10, 70), team=AWAY)
GAIN = extra(11, "5", "B.", spot(HOME, 2, 6, 66), roles=CARRY)


@pytest.mark.parametrize(
    ("after", "score", "possessions", "up_next"),
    [
        ((), (0, 0), (0,), Next.DOWN),
        ((GAIN,), (0, 0), (0,), Next.DOWN),
        (
            (GAIN, extra(12, "52", "E punts 50 yards.", spot(AWAY, 1, 10, 80))),
            (0, 0),
            (0, 1),
            Next.DOWN,
        ),
        (
            (extra(12, "52", "E punts. MUFFS, RECOVERED.", spot(HOME, 1, 10, 30)),),
            (0, 0),
            (0, 1, 0),
            Next.DOWN,
        ),
        (
            (extra(12, "52", "E punts. PENALTY. No Play.", spot(HOME, 4, 1, 50)),),
            (0, 0),
            (0,),
            Next.DOWN,
        ),
        (
            (
                extra(
                    12, "59", "Good.", spot(HOME, -1, 10, 0), **SIX | {"score": (3, 0)}
                ),
            ),
            (3, 0),
            (0,),
            Next.KICKOFF,
        ),
        (
            (
                extra(
                    12, "36", SCORED, spot(AWAY, -1, 10, 0), **SIX | {"score": (0, 6)}
                ),
            ),
            (0, 6),
            (0, 1),
            Next.TRY,
        ),
    ],
    ids=[
        "kickoff returned",
        "first possession",
        "punt",
        "muffed punt",
        "punt called back",
        "field goal",
        "interception returned",
    ],
)
def test_overtime_says_who_has_had_the_ball(
    history: SqliteHistory,
    after: tuple[Fact, ...],
    score: tuple[int, int],
    possessions: tuple[int, ...],
    up_next: Next,
) -> None:
    shown = state(score, period=5, clock="7:30")
    found, now = started(history, shown, KICKOFF, RUN, KICKS, *after)
    assert now.seconds == 0
    assert now.overtime == Overtime(450, possessions)
    assert (found.up_next, found.snapshot.score) == (up_next, score)
    assert found.clock == "OT 7:30"


@pytest.mark.parametrize(
    ("period", "clocks", "facts"),
    [(1, ("9:40", "9:20"), ()), (5, ("7:30", "7:10"), (KICKS, GAIN))],
    ids=["regulation", "overtime"],
)
def test_the_clock_running_is_no_play(
    history: SqliteHistory,
    period: int,
    clocks: tuple[str, str],
    facts: tuple[Fact, ...],
) -> None:
    earlier, later = (state(period=period, clock=clock) for clock in clocks)
    was, before = started(history, earlier, KICKOFF, RUN, *facts)
    now, after = started(history, later)
    assert before != after
    assert was.played == now.played


def test_losing_the_kickoff_counts_as_having_had_the_ball(
    history: SqliteHistory,
) -> None:
    lost = extra(
        10, "29", "A kicks 65 yards. FUMBLES.", spot(AWAY, 1, 10, 30), team=AWAY
    )
    _, now = started(history, state(period=5, clock="9:55"), KICKOFF, RUN, lost)
    assert now.overtime == Overtime(500, (0, 1))


def test_each_side_gets_two_timeouts_in_overtime(history: SqliteHistory) -> None:
    keep(history, NOW, club(HOME, "BAL", "Baltimore", "Ravens"))
    down = spot(HOME, 1, 10, 65)
    facts = [
        play(3, "21", "Timeout #3 by BLT at 00:17.", down, period=4, clock=17),
        extra(12, "21", "Timeout #1 by BLT at 08:00.", down),
    ]
    shown = state(period=5, clock="7:50")
    _, now = started(history, shown, KICKOFF, RUN, KICKS, GAIN, *facts)
    assert (now.own_timeouts, now.other_timeouts) == (1, 2)


def test_a_finished_game_is_its_lines(history: SqliteHistory) -> None:
    final = state((7, 7), status="post", kind="STATUS_FINAL", period=5, clock="0:00")
    line = {53: 1, 42: 5}
    found, _ = started(history, final, KICKOFF, touchdown(), stats(WR, line))
    assert found.up_next == Next.NOTHING
    assert found.snapshot.recorded == ({WR: line}, {})
    assert (found.last_play, found.plays[-1]) == (SCORED, int(f"{GAME}3"))


@pytest.mark.parametrize(
    ("facts", "why"),
    [
        ((), "never read"),
        ((state(),), "none of its plays"),
        ((state(period=6), KICKOFF, RUN), "second overtime"),
        ((state(period=4, clock="0:00"), KICKOFF, RUN), "has not ended the period"),
        ((state(period=5, clock="0:00"), KICKOFF, LATER), "has not ended the period"),
        (
            (
                state(period=2, clock="0:00"),
                play(3, "5", "B.", spot(1, 2, 6, 61), period=2, clock=90),
            ),
            "has not ended the period",
        ),
        ((state(status="pre"), KICKOFF, RUN), "since it kicked off"),
        ((state(status="post", kind="STATUS_POSTPONED"),), "STATUS_POSTPONED"),
        (
            (state(), KICKOFF, play(2, "5", "B.", {"down": 0, "yardsToEndzone": 0})),
            "who has the ball",
        ),
        (
            (state(period=3, clock="15:00"), play(3, "5", "B.", spot(1, 2, 6, 61))),
            "second half's kickoff",
        ),
    ],
)
def test_a_state_that_cannot_be_gone_on_from_says_why(
    history: SqliteHistory, facts: tuple[Fact, ...], why: str
) -> None:
    found = start(history, facts)
    assert isinstance(found, str)
    assert why in found


def test_before_its_first_play_a_game_is_its_pregame_forecast(
    history: SqliteHistory,
) -> None:
    before = start(history, (state(status="pre"),), EARLY - timedelta(minutes=5))
    kicked = start(history, (state(clock="15:00"),))
    for found in (before, kicked):
        assert isinstance(found, LiveStart)
        assert found.snapshot.state is None


def test_the_latest_passers_are_named_and_a_sack_is_no_pass(
    history: SqliteHistory,
) -> None:
    thrown = [
        play(
            number,
            kind,
            "C pass.",
            spot(HOME, 1, 10, 65),
            roles={"passer": passer} | ({"sackedBy": 99} if kind == "7" else {}),
        )
        for number, (kind, passer) in enumerate(
            [("3", QB), ("24", QB), ("3", RB), ("7", QB), ("26", RB), ("3", AWAY_QB)],
            start=2,
        )
    ]
    found, _ = started(history, state(), KICKOFF, *thrown)
    assert found.snapshot.recent_passers == ((QB, RB, RB), (AWAY_QB,))
    home, away = found.snapshot.opportunities
    assert home[-2] == Opportunity(1, sack=QB, distance=10)
    assert away == (Opportunity(2, passer=AWAY_QB, distance=10),)


def test_drives_include_unlisted_players_and_only_standing_attempts(
    history: SqliteHistory,
) -> None:
    end = spot(HOME, 1, 10, 50)
    thrown = {"passer": QB, "receiver": WR}
    found, _ = started(
        history,
        state(),
        KICKOFF,
        RUN,
        play(3, "3", "Incomplete.", end, roles=thrown, drive=70),
        play(4, "3", "Incomplete. No Play.", end, roles=thrown),
        play(5, "5", "Direct snap.", end, roles={"rusher": 99}, distance=1),
        play(
            6,
            "5",
            "Illegal forward pass.",
            end,
            roles={"rusher": QB, "passer": QB},
            drive=72,
        ),
    )
    assert found.snapshot.opportunities[0] == (
        Opportunity(1, runner=RB, distance=10),
        Opportunity(1, passer=QB, target=WR, distance=10),
        Opportunity(1, runner=99, distance=1),
        Opportunity(2, runner=QB, distance=10),
    )
    assert found.snapshot.recent_passers[0] == (QB,)
    assert found.snapshot.recorded[0][QB][23] == 1

    later = NOW + timedelta(seconds=10)
    corrected, _ = started(
        history,
        play(
            3, "3", "Incomplete.", end, roles={"passer": QB, "receiver": RB}, drive=70
        ),
        now=later,
    )
    assert corrected.snapshot.opportunities[0][1].target == RB
    earlier = live_start(history, read(history, NOW)[GAME], season=SEASON, now=NOW)
    assert earlier == found


def test_every_moment_of_a_real_touchdown_says_what_comes_next(
    history: SqliteHistory,
) -> None:
    clip = json.loads((RECORDED / "touchdown.json").read_text())
    document = clip["document"] | {"statistics": {}}
    away, home, game_id = 34, 21, 401873140
    given = read(history, NOW)[GAME]
    game = replace(
        given,
        game=replace(given.game, game_id=game_id, home_team_id=home, away_team_id=away),
    )
    plays: dict[int, Mapping[str, Any]] = {}
    went = []
    for message in clip["messages"]:
        apply_patch(document, message.get("changes", []), in_place=True)
        live = parse_live_games(document).games[game_id]
        plays |= live.plays
        record = LiveRecord(state=live.state, plays=plays, stats={}, injuries={})
        clubs = {home: {"abbrev": "PHI"}, away: {"abbrev": "HOU"}}
        found = live_starts._start(game, record, clubs=clubs, now=NOW)
        went.append((found.up_next, found.snapshot.score))
    assert list(dict.fromkeys(went)) == [
        (Next.DOWN, (0, 0)),
        (Next.TRY, (0, 6)),
        (Next.KICKOFF, (0, 7)),
        (Next.DOWN, (0, 7)),
    ]


def named(player: int, name: str, status: str = "ACTIVE") -> Fact:
    return Fact(
        "players",
        (SEASON, player),
        (name, HOME, player % 10, "[20]", status, None, None),
    )


def report(source: str, text: str | None, number: int = 2) -> Fact:
    return Fact("play_reports", (SEASON, GAME, source, int(f"{GAME}{number}")), (text,))


def note(player: int, text: str | None, status: str = "Questionable") -> Fact:
    value = (
        None if text is None else json.dumps({"status": status, "shortComment": text})
    )
    return Fact("live_injuries", (SEASON, GAME, player), (value,))


def test_the_first_copy_names_the_player_until_corrected(
    history: SqliteHistory,
) -> None:
    first = "C1-L.Burden was injured during the play."
    corrected = "C1-K.Monangai was injured during the play."
    keep(history, EARLY, named(WR, "Luther Burden III"), named(RB, "Kyle Monangai"))
    found, _ = started(history, state(), KICKOFF, RUN, report("drive", first))
    assert found.snapshot.injuries == {WR: 0}
    later = NOW + timedelta(seconds=3)
    found, _ = started(history, report("lastPlay", corrected), now=later)
    assert found.snapshot.injuries == {RB: 0}
    found, _ = started(history, report("plays", first), now=later)
    assert found.snapshot.injuries == {RB: 0}
    earlier = live_start(history, read(history, NOW)[GAME], season=SEASON, now=NOW)
    assert isinstance(earlier, LiveStart) and earlier.snapshot.injuries == {WR: 0}
    found, _ = started(history, report("lastPlay", None), now=later)
    assert not found.snapshot.injuries


def test_an_ambiguous_name_is_not_assumed_to_be_the_runner(
    history: SqliteHistory,
) -> None:
    keep(history, EARLY, named(WR, "Joe Smith"), named(RB, "John Smith"))
    found, _ = started(
        history,
        state(),
        KICKOFF,
        RUN,
        report("plays", "C1-J.Smith was injured during the play."),
    )
    assert not found.snapshot.injuries


@pytest.mark.parametrize(
    ("called", "text", "hurt"),
    [
        ("A.St. Brown", "B up the middle.", WR),
        ("Br.Robinson", "B up the middle.", QB),
        ("Bi.Robinson", "B up the middle.", RB),
        ("Bi.Robinson", "Bi.Robinson up the middle.", RB),
        ("Br.Robinson", "Lateral to Br.Robinson.", QB),
        ("B.Robinson", "B up the middle.", None),
        ("B.Robinson", "B.Robinson up the middle.", RB),
        ("Br.Robinson", "B.Robinson up the middle.", QB),
        ("Br.Robinson", "B.Robinson up the middle. Br.Robinson holds.", QB),
        ("Bi.Robinson", "B.Robinson up the middle.", None),
        ("J.Sturdivant", "B up the middle.", K),
        ("J.Sturdivant II", "B up the middle.", K),
        ("A.St. Brown II", "B up the middle.", None),
        ("B.Robinson", "B.Robinson fumbles, recovered by C2-F.Warner.", RB),
    ],
)
def test_an_announcement_names_players_as_the_plays_do(
    history: SqliteHistory, called: str, text: str, hurt: int | None
) -> None:
    keep(
        history,
        EARLY,
        named(QB, "Brian Robinson Jr."),
        named(RB, "Bijan Robinson"),
        named(WR, "Amon-Ra St. Brown"),
        named(K, "J. Michael Sturdivant II"),
    )
    said = f"{text} C1-{called} was injured during the play."
    run = play(2, "5", said, spot(HOME, 2, 6, 61), yards=4, roles={"rusher": RB})
    found, _ = started(history, state(), KICKOFF, run)
    assert found.snapshot.injuries == ({} if hurt is None else {hurt: 0})


@pytest.mark.parametrize(
    ("text", "hurt"),
    [
        (
            "Marks is being evaluated for a possible concussion and is questionable to return to Sunday's game.",
            True,
        ),
        ("Marks (head) is being evaluated for a concussion Sunday night.", True),
        ("Marks will be evaluated and is questionable for next week.", False),
    ],
)
def test_a_concussion_evaluation_counts_as_hurt(
    history: SqliteHistory, text: str, hurt: bool
) -> None:
    started(history, state(), KICKOFF, RUN)
    found, _ = started(history, note(RB, text))
    assert found.snapshot.injuries == ({RB: 0} if hurt else {})


def test_an_injury_no_play_announced_is_told_apart(history: SqliteHistory) -> None:
    keep(history, EARLY, named(RB, "Woody Marks"), named(WR, "Joe Jones"))
    said = "C1-J.Jones was injured during the play."
    started(history, state(), KICKOFF, RUN, report("plays", said))
    found, _ = started(
        history,
        named(RB, "Woody Marks", "QUESTIONABLE"),
        note(WR, "Jones (knee) is questionable to return."),
    )
    assert found.snapshot.injuries == {RB: 0, WR: 0}
    assert found.snapshot.unannounced == {RB}
    found, _ = started(
        history,
        play(3, "5", "B.", spot(HOME, 3, 2, 57), roles=CARRY, yards=4),
        report("plays", "C1-W.Marks was injured during the play.", 3),
    )
    assert RB in found.snapshot.injuries and not found.snapshot.unannounced


def test_a_note_on_the_injury_he_returned_from_is_not_a_second_one(
    history: SqliteHistory,
) -> None:
    started(history, state(), KICKOFF, RUN)
    found, _ = started(history, note(RB, "questionable"))
    assert found.snapshot.injuries == {RB: 0}
    started(history, play(3, "5", "B.", spot(HOME, 3, 2, 57), roles=CARRY, yards=4))
    found, _ = started(history, note(RB, "Marks (neck) is questionable to return."))
    assert found.snapshot.returned == {RB} and not found.snapshot.injuries
    found, _ = started(history, note(RB, "doubtful"))
    assert found.snapshot.injuries == {RB: 0} and not found.snapshot.returned


def test_an_erased_play_and_a_teammates_play_can_report_injury_and_return(
    history: SqliteHistory,
) -> None:
    keep(history, EARLY, named(WR, "Drew Jones Jr."))
    erased = play(
        2,
        "8",
        "C1-D.Jones was injured during the play. No Play.",
        spot(HOME, 1, 10, 65),
    )
    down = play(3, "5", "B.", spot(HOME, 2, 6, 61), roles=CARRY)
    found, _ = started(history, state(), KICKOFF, erased, down)
    assert found.snapshot.injuries == {WR: 1}
    found, _ = started(
        history, report("drive", "C1-D.Jones has returned to the game.", 3)
    )
    assert found.snapshot.returned == {WR} and not found.snapshot.injuries
    found, _ = started(
        history, report("drive", "C1-D.Jones was injured during the play.", 4)
    )
    assert found.snapshot.injuries == {WR: 0} and not found.snapshot.returned


def test_notes_can_confirm_a_ruling_but_disappearing_does_not_mean_back(
    history: SqliteHistory,
) -> None:
    started(history, state(), KICKOFF, RUN)
    found, _ = started(
        history,
        note(
            RB,
            "Marks sustained an ankle injury during Thursday's game at Philadelphia.",
        ),
    )
    assert found.snapshot.injuries == {RB: 0}
    found, _ = started(history, note(RB, None))
    assert found.snapshot.injuries == {RB: 0}
    found, _ = started(
        history,
        note(RB, "Marks won't return to Thursday's game."),
        note(WR, "Jones won't return next week.", "Out"),
    )
    assert found.snapshot.injuries == {RB: None}
    found, _ = started(
        history, play(3, "5", "B.", spot(HOME, 3, 2, 57), roles=CARRY, yards=4)
    )
    assert found.snapshot.returned == {RB} and not found.snapshot.injuries
    assert not found.snapshot.opportunities[0][-1].missing


def test_relief_uses_only_a_previous_week_as_known_at_the_live_read(
    history: SqliteHistory,
) -> None:
    reserve = 91

    def projection(week: int, attempts: int) -> Fact:
        return Fact(
            "projections", (SEASON, reserve, WEEK, week), (json.dumps({0: attempts}),)
        )

    keep(
        history,
        EARLY,
        named(reserve, "New Passer"),
        projection(PERIOD - 3, 31),
        projection(PERIOD - 2, 24),
        projection(PERIOD - 1, 1),
        projection(PERIOD + 1, 32),
    )
    found, _ = started(
        history,
        state(),
        KICKOFF,
        RUN,
        play(3, "3", "Incomplete.", spot(HOME, 3, 6, 61), roles={"passer": reserve}),
    )
    assert found.snapshot.prior_passers == {reserve: {0: 24}}
    keep(history, NOW + timedelta(seconds=1), projection(PERIOD - 1, 33))
    assert (
        live_start(history, read(history, NOW)[GAME], season=SEASON, now=NOW) == found
    )


def test_a_return_ends_the_replacements_streak(history: SqliteHistory) -> None:
    keep(history, EARLY, named(QB, "Joe Smith"))
    found, _ = started(
        history,
        state(),
        KICKOFF,
        RUN,
        report("drive", "C1-J.Smith was injured during the play."),
        *(
            play(
                i,
                "24",
                "B pass to D.",
                spot(HOME, 1, 10, 50),
                roles={"passer": RB, "receiver": WR},
            )
            for i in (3, 4)
        ),
    )
    assert found.snapshot.recent_passers[0] == (RB, RB)
    assert found.snapshot.injuries == {QB: 2}
    assert [down.missing for down in found.snapshot.opportunities[0]] == [
        set(),
        {QB},
        {QB},
    ]
    found, _ = started(
        history, report("plays", "C1-J.Smith has returned to the game.", 4)
    )
    assert found.snapshot.recent_passers[0] == ()
    assert found.snapshot.passer_start == (3, 0)
    assert not found.snapshot.injuries
    found, _ = started(history, play(5, "5", "B.", spot(HOME, 2, 6, 61), roles=CARRY))
    assert [down.missing for down in found.snapshot.opportunities[0]] == [
        set(),
        {QB},
        {QB},
        set(),
    ]


def test_correcting_a_ruling_leaves_the_other_sources_intact(
    history: SqliteHistory,
) -> None:
    started(history, state(), KICKOFF, RUN)
    started(history, note(RB, "Marks won't return to the game."))
    found, _ = started(
        history, note(RB, "Marks is questionable to return to the game.")
    )
    assert found.snapshot.injuries == {RB: 0}
    keep(history, NOW, named(RB, "Woody Marks", "OUT"))
    found, _ = started(
        history, note(RB, "Marks is questionable to return to the game.")
    )
    assert found.snapshot.injuries == {RB: None}
    found, _ = started(history, note(RB, "Marks is back in the game."))
    assert found.snapshot.returned == {RB}


def test_a_return_on_the_same_play_uses_its_first_receipt(
    history: SqliteHistory,
) -> None:
    keep(history, EARLY, named(WR, "Joe Jones"))
    started(history, state(), KICKOFF, RUN)
    status = Fact("live_injuries", (SEASON, GAME, WR), (json.dumps({"status": "Out"}),))
    found, _ = started(history, status)
    assert found.snapshot.injuries == {WR: None}
    back = "C1-J.Jones has returned to the game."
    found, _ = started(history, report("lastPlay", back))
    assert found.snapshot.returned == {WR}
    found, _ = started(
        history,
        note(
            WR,
            "Jones won't return to Sunday's Week 9 game and will be evaluated next week.",
        ),
    )
    assert found.snapshot.injuries == {WR: None}
    found, _ = started(history, report("plays", back))
    assert found.snapshot.injuries == {WR: None}


def test_a_second_injury_note_can_follow_a_carry(history: SqliteHistory) -> None:
    started(history, state(), KICKOFF, RUN)
    started(history, note(RB, "Marks (ankle) is questionable to return."))
    found, _ = started(
        history, play(3, "5", "B.", spot(HOME, 3, 2, 57), roles=CARRY, yards=4)
    )
    assert found.snapshot.returned == {RB}
    found, _ = started(history, note(RB, "Marks (knee) is questionable to return."))
    assert found.snapshot.injuries == {RB: 0} and not found.snapshot.returned


def test_only_earlier_carries_as_a_specialist_on_this_club_count(
    history: SqliteHistory,
) -> None:
    def rush(
        game: int, n: int, distance: int, team: int = HOME, text: str = "Run."
    ) -> Fact:
        return play(
            n,
            "5",
            text,
            spot(team, 1, 10, 44),
            roles={"rusher": 15},
            distance=distance,
            team=team,
            game=game,
        )

    keep(
        history,
        BEFORE,
        details(15, HOME, 1, "ACTIVE"),
        line(15, {23: 1, 24: 3, 25: 0.1}),
        scheduled(89, PERIOD - 4, EARLY - timedelta(weeks=4), HOME, AWAY),
        rush(89, 1, 6),
        stats(15, {64: 1}, game=89),
        scheduled(90, PERIOD - 3, EARLY - timedelta(weeks=3), 3, AWAY),
        rush(90, 1, 8, 3),
        scheduled(91, PERIOD - 2, EARLY - timedelta(weeks=2), HOME, AWAY),
        play(1, "3", "Pass.", spot(HOME, 2, 10, 45), roles={"passer": 15}, game=91),
        rush(91, 2, 9),
        scheduled(92, PERIOD - 1, EARLY - timedelta(weeks=1), HOME, AWAY),
        rush(92, 1, 1),
        rush(92, 2, 5, text="No Play"),
        rush(92, 3, 1, AWAY),
        rush(92, 5, 10, text="QB kneels."),
        rush(92, 6, 2, text="QB scrambles left end."),
        play(
            7,
            "5",
            "Illegal forward pass.",
            spot(HOME, 2, 5, 40),
            distance=1,
            roles={"rusher": 15, "passer": 15},
            game=92,
        ),
        rush(201, 1, 4),
    )
    keep(history, NOW, rush(92, 4, 7))
    game = read(history, BEFORE)[GAME]
    before = live_start(history, game, season=SEASON, now=BEFORE)
    assert isinstance(before, LiveStart)
    assert before.snapshot.prior_carries == {15: (1, 1)}
    assert read(history, NOW)[GAME].prior_carries == {15: (1, 1, 7)}


def test_short_runs_follow_the_club_and_the_plays_known_at_the_time(
    history: SqliteHistory,
) -> None:
    def earlier(game: int, club: int) -> list[Fact]:
        end = spot(club, 1, 10, 40)
        return [
            play(i, "3", "Pass.", end, roles={"passer": QB}, team=club, game=game)
            for i in range(1, 16)
        ]

    def rush(
        game: int,
        n: int,
        club: int,
        runner: int,
        down: int,
        distance: int = 1,
        text: str = "Run.",
    ) -> Fact:
        return play(
            n,
            "5",
            text,
            spot(club, 1, 10, 40),
            roles={"rusher": runner},
            team=club,
            game=game,
            down=down,
            distance=distance,
        )

    keep(
        history,
        BEFORE,
        scheduled(90, PERIOD - 2, EARLY - timedelta(weeks=2), 3, AWAY),
        *earlier(90, 3),
        rush(90, 16, 3, QB, 4),
        scheduled(91, PERIOD - 1, EARLY - timedelta(weeks=1), HOME, AWAY),
        *earlier(91, HOME),
        rush(91, 16, HOME, QB, 3),
        rush(91, 17, HOME, QB, 4, 2),
        rush(91, 18, HOME, RB, 2),
        rush(91, 19, HOME, QB, 4, text="QB scrambles."),
        rush(91, 20, HOME, QB, 3, text="QB kneels."),
        rush(91, 21, HOME, QB, 3, text="No Play"),
        *earlier(201, HOME),
        rush(201, 16, HOME, QB, 4),
    )
    keep(history, NOW, rush(91, 16, HOME, RB, 4))
    game = read(history, BEFORE)[GAME]
    start = live_start(history, game, season=SEASON, now=BEFORE)
    assert isinstance(start, LiveStart)
    assert start.snapshot.short_runs == (((QB, True),), ())
    assert read(history, NOW)[GAME].short_runs == (((QB, False),), ())
