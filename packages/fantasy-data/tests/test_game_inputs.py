"""A game drawn from the wrong week, club, or moment looks as plausible as one
drawn from the right one."""

import json
from collections.abc import Iterator, Mapping
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from espn_fantasy import POSITION_NAMES
from fantasy_data.game_inputs import GameInput, game_inputs
from fantasy_state import (
    INACTIVES,
    LEAGUE,
    NFL_CLUB,
    NFL_GAME,
    TEMPLATE,
    WEEK,
    Fact,
    SqliteHistory,
    open_history_store,
)

SEASON, PERIOD = 2026, 9
EARLY = datetime(2026, 11, 8, 18, tzinfo=UTC)
LATE = EARLY + timedelta(hours=3)
BEFORE = EARLY - timedelta(hours=1)
KICKOFFS = {
    101: (PERIOD, EARLY, 1, 2),
    102: (PERIOD, LATE, 3, 4),
    201: (PERIOD + 1, EARLY + timedelta(weeks=1), 1, 3),
}
"""Each game's week, kickoff, home club, and away club."""

LINES: Mapping[int, tuple[int, dict[int, float]]] = {
    1: (1, {0: 30, 1: 20, 3: 220, 4: 1.5}),
    2: (2, {23: 25, 24: 100, 58: 6, 53: 5, 42: 40, 43: 0.25}),
    3: (3, {58: 22, 53: 15, 42: 180, 43: 1.25}),
    4: (5, {84: 2}),
}
"""Each of a club's players by the last digit of his id: his position, and his
projected stats."""


EXTRA = {58: 3, 53: 2, 42: 20, 43: 0.1}
"""A receiver's line beyond what makes a club add up."""


def defense(club: int) -> int:
    return -16000 - club


def line(player: int, stats: Mapping[int, float] | None) -> Fact:
    return Fact(
        "projections",
        (SEASON, player, WEEK, PERIOD),
        (None if stats is None else json.dumps(stats),),
    )


def details(player: int, club: int, position: int, status: str | None) -> Fact:
    return Fact(
        "players",
        (SEASON, player),
        (f"Player {player}", club, position, "[20]", status, None, None),
    )


def club_facts(club: int) -> list[Fact]:
    facts = [
        details(defense(club), club, 16, None),
        line(defense(club), {99: 2.5}),
    ]
    for player, (position, stats) in LINES.items():
        facts.append(details(club * 10 + player, club, position, "ACTIVE"))
        facts.append(line(club * 10 + player, stats))
    return facts


def scheduled(game: int, week: int, kickoff: datetime, home: int, away: int) -> Fact:
    return Fact(
        "nfl_schedule",
        (SEASON, NFL_GAME, game),
        (
            json.dumps(
                {
                    "id": game,
                    "scoringPeriodId": week,
                    "homeProTeamId": home,
                    "awayProTeamId": away,
                    "date": int(kickoff.timestamp() * 1000),
                    "startTimeTBD": False,
                    "validForLocking": True,
                }
            ),
        ),
    )


def week_facts() -> list[Fact]:
    clubs = [
        Fact(
            "nfl_schedule",
            (SEASON, NFL_CLUB, club),
            (json.dumps({"id": club, "abbrev": f"C{club}", "byeWeek": 5}),),
        )
        for club in range(1, 5)
    ]
    games = [
        scheduled(game, week, kickoff, home, away)
        for game, (week, kickoff, home, away) in KICKOFFS.items()
    ]
    return clubs + games + [fact for club in range(1, 5) for fact in club_facts(club)]


def keep(
    history: SqliteHistory, at: datetime, *facts: Fact, source: str = TEMPLATE
) -> None:
    history.record_attempt(
        source=source,
        started_at=at.timestamp() - 1,
        finished_at=at.timestamp(),
        outcome="read",
        season=SEASON,
        scope={},
        facts=facts,
    )


@pytest.fixture
def history(tmp_path: Path) -> Iterator[SqliteHistory]:
    kept = open_history_store(tmp_path / "history.sqlite3")
    keep(kept, BEFORE, *week_facts())
    yield kept
    kept.close()


def read(
    history: SqliteHistory, now: datetime, sits: Mapping[int, float] | None = None
) -> dict[int, GameInput]:
    found = game_inputs(history, season=SEASON, week=PERIOD, now=now, sits=sits)
    return {one.game.game_id: one for one in found}


def test_a_week_holds_every_player_of_both_clubs_home_first(
    history: SqliteHistory,
) -> None:
    games = read(history, BEFORE)
    assert list(games) == [101, 102]
    game = games[101]
    assert [set(side) for side in game.sides] == [
        {11, 12, 13, 14, defense(1)},
        {21, 22, 23, 24, defense(2)},
    ]
    assert (game.incomplete, game.read_at) == (None, BEFORE)
    assert (game.positions[11], game.positions[defense(2)]) == (1, 16)
    # The healthy still miss a few games, and a defense none.
    assert 0 < game.sits[13] < 0.1
    assert game.sits[defense(1)] == 0


def test_a_change_before_kickoff_reaches_only_its_own_game(
    history: SqliteHistory,
) -> None:
    first = read(history, BEFORE)
    later = BEFORE + timedelta(minutes=5)
    keep(history, later, line(12, {**LINES[2][1], 24: 80}))
    second = read(history, later)
    assert second[101].sides[0][12][24] == 80
    assert second[101].sides[1] == first[101].sides[1]
    assert second[102].sides == first[102].sides


def test_a_roster_move_in_the_league_changes_nothing(history: SqliteHistory) -> None:
    first = read(history, BEFORE)
    keep(
        history,
        BEFORE + timedelta(minutes=5),
        Fact("league_state", (SEASON, 1, "roster", 4), ('[{"playerId": 13}]',)),
        source=LEAGUE,
    )
    assert read(history, BEFORE + timedelta(minutes=5)) == first


def test_a_kickoff_fixes_a_games_lines_and_clubs(history: SqliteHistory) -> None:
    first = read(history, BEFORE)
    under_way = EARLY + timedelta(minutes=30)
    keep(
        history,
        under_way,
        line(12, {**LINES[2][1], 24: 80}),
        line(32, {**LINES[2][1], 24: 80}),
        details(13, 4, 3, "ACTIVE"),
    )
    games = read(history, under_way)
    assert games[101].sides == first[101].sides
    assert games[101].positions == first[101].positions
    assert games[101].read_at == BEFORE
    assert games[102].sides[0][32][24] == 80
    # He has moved to a club still to play, and stays in the game he began.
    assert 13 not in games[102].positions


def test_a_player_ruled_out_during_a_game_misses_the_rest(
    history: SqliteHistory,
) -> None:
    under_way = EARLY + timedelta(minutes=30)
    keep(history, under_way, details(13, 1, 3, "OUT"))
    game = read(history, under_way)[101]
    assert (game.sits[13], game.sits[12]) == (1, 0)
    assert 13 in game.sides[0]


@pytest.mark.parametrize("listed", [True, False])
def test_a_player_who_sat_a_game_still_sits_once_it_is_under_way(
    history: SqliteHistory, listed: bool
) -> None:
    """ESPN can leave Questionable or Doubtful on him past the kickoff."""
    keep(history, BEFORE, details(13, 1, 3, "QUESTIONABLE" if listed else "DOUBTFUL"))
    if listed:
        out = json.dumps([["Player 13", "WR"]])
        fact = Fact("inactives", (SEASON, PERIOD, "C1"), (out,))
        keep(history, BEFORE, fact, source=INACTIVES)
    assert read(history, EARLY + timedelta(minutes=30))[101].sits[13] == 1


def test_a_player_without_a_line_moves_to_his_new_clubs_game(
    history: SqliteHistory,
) -> None:
    keep(history, BEFORE, details(15, 1, 3, "OUT"))
    keep(history, EARLY + timedelta(minutes=30), details(15, 3, 3, "OUT"))
    games = read(history, EARLY + timedelta(minutes=30))
    assert 15 not in games[101].positions
    assert 0.5 < games[102].sits[15] < 1


def test_chances_already_worked_out_stand(history: SqliteHistory) -> None:
    worked_out = read(history, BEFORE)[101].sits
    game = read(history, BEFORE, {13: 0.4, 12: 0.0})[101]
    assert game.sits == {**worked_out, 13: 0.4, 12: 0.0}


FULL = "Full Participation in Practice"
LIMITED = "Limited Participation in Practice"


def report(club: str, *rows: tuple[int, str, str]) -> Fact:
    """A club's filing, with each player's last practice and designation."""
    filed = {
        f"player-{player}": [
            f"Player {player}",
            POSITION_NAMES[LINES[player % 10][0]],
            "Knee",
            *row,
        ]
        for player, *row in rows
    }
    return Fact("injury_reports", (SEASON, PERIOD, club), (json.dumps(filed),))


def test_only_the_final_report_puts_a_player_short_of_practice_in_doubt(
    history: SqliteHistory,
) -> None:
    none = "Did Not Participate In Practice"
    practiced = (12, LIMITED, ""), (13, none, "")
    keep(history, BEFORE + timedelta(minutes=1), report("C1", *practiced), source="nfl")
    assert not read(history, BEFORE + timedelta(minutes=2))[101].questionable
    designated = (
        report("C1", (12, LIMITED, "Questionable"), (13, none, "")),
        report("C2", (22, FULL, "Questionable"), (23, none, "Questionable")),
        report("C3", (32, LIMITED, "Out"), (33, "", "Questionable")),
    )
    keep(history, BEFORE + timedelta(minutes=3), *designated, source="nfl")
    games = read(history, LATE + timedelta(hours=1))
    assert games[101].questionable == {12, 23}
    assert not games[102].questionable


@pytest.mark.parametrize("listed", [True, False])
def test_a_teammate_with_his_name_puts_nobody_in_doubt(
    history: SqliteHistory, listed: bool
) -> None:
    namesake = {
        "his": ["Player 12", "RB", "Knee", FULL, ""],
        "other": ["Player 12 II", "CB", "Knee", LIMITED, "Questionable"],
    }
    if not listed:
        del namesake["his"]
    filing = Fact("injury_reports", (SEASON, PERIOD, "C1"), (json.dumps(namesake),))
    keep(history, BEFORE + timedelta(minutes=1), filing, source="nfl")
    assert not read(history, BEFORE + timedelta(minutes=2))[101].questionable


def test_a_designation_taken_back_leaves_nobody_in_doubt(
    history: SqliteHistory,
) -> None:
    for minute, designation in ((1, "Questionable"), (3, "")):
        filing = report("C1", (12, LIMITED, designation))
        keep(history, BEFORE + timedelta(minutes=minute), filing, source="nfl")
        game = read(history, BEFORE + timedelta(minutes=minute + 1))[101]
        assert bool(game.questionable) == bool(designation)


def test_a_finished_week_is_refused(history: SqliteHistory) -> None:
    with pytest.raises(ValueError, match="over"):
        read(history, EARLY + timedelta(days=4))


def test_a_receiver_listed_under_no_club_is_placed(history: SqliteHistory) -> None:
    keep(history, BEFORE, details(13, 0, 3, "ACTIVE"))
    game = read(history, BEFORE)[101]
    assert game.incomplete is None
    assert 13 in game.sides[0]
    assert game.positions[13] == 3


def test_a_line_left_on_a_player_ruled_out_is_dropped(history: SqliteHistory) -> None:
    keep(history, BEFORE, details(15, 1, 3, "OUT"), line(15, EXTRA))
    game = read(history, BEFORE)[101]
    assert game.incomplete is None
    assert game.sides[0][15] == {}
    assert game.set_aside == {15}
    assert game.sits[15] > 0.5


STARTS = {0: 28, 1: 18, 3: 212, 4: 1.3}
"""A second starting passer's line, which nobody is projected to catch."""


@pytest.mark.parametrize("extra", [11, 15])
def test_only_the_passer_the_receivers_add_up_to_starts(
    history: SqliteHistory, extra: int
) -> None:
    """ESPN can change who starts and leave the other's line for hours."""
    other = 26 - extra
    both = {other: LINES[1][1], extra: STARTS}
    keep(
        history,
        BEFORE,
        details(15, 1, 1, "ACTIVE"),
        *(line(player, stats) for player, stats in both.items()),
    )
    game = read(history, BEFORE)[101]
    assert (game.sides[0][extra], game.sides[0][other]) == ({}, LINES[1][1])
    assert game.set_aside == {extra}
    assert not game.uneven


def test_a_starter_ruled_out_never_costs_his_replacement_the_start(
    history: SqliteHistory,
) -> None:
    """The receivers still add up to him, until ESPN gets to them."""
    facts = details(11, 1, 1, "OUT"), details(15, 1, 1, "ACTIVE"), line(15, STARTS)
    keep(history, BEFORE, *facts)
    assert read(history, BEFORE)[101].sides[0][15] == STARTS


def test_two_starting_passers_once_the_one_named_is_inactive(
    history: SqliteHistory,
) -> None:
    keep(history, BEFORE, details(15, 1, 1, "ACTIVE"), line(15, STARTS))
    game = read(history, BEFORE, sits={11: 1.0, 15: 0.0})[101]
    assert (game.sides[0][11], game.sides[0][15]) == ({}, STARTS)
    assert game.set_aside == frozenset()


def test_two_starting_passers_are_left_where_neither_is_the_extra(
    history: SqliteHistory,
) -> None:
    keep(
        history,
        BEFORE,
        details(15, 1, 1, "ACTIVE"),
        line(15, STARTS),
        line(13, {**LINES[3][1], 42: 200}),
    )
    game = read(history, BEFORE)[101]
    assert game.sides[0][11] and game.sides[0][15]
    assert game.uneven


def test_a_player_whose_line_was_withdrawn_stays_in_the_game(
    history: SqliteHistory,
) -> None:
    keep(history, BEFORE, details(15, 1, 3, "DOUBTFUL"), line(15, EXTRA))
    keep(history, BEFORE + timedelta(minutes=5), line(15, None))
    game = read(history, BEFORE + timedelta(minutes=5))[101]
    assert game.sides[0][15] == {}
    assert (game.positions[15], game.set_aside) == (3, frozenset({15}))
    assert 0.5 < game.sits[15] < 1


SHARE = {58: 11, 53: 7.5, 42: 90, 43: 0.625}
"""Half of what player 13 has."""


def withdrawn(
    history: SqliteHistory, at: datetime, player: int, *others: Fact
) -> dict[int, GameInput]:
    """The week once ESPN has pulled a doubtful player's line."""
    club, position = player // 10, LINES.get(player % 10, (3,))[0]
    facts = details(player, club, position, "DOUBTFUL"), line(player, None)
    keep(history, at, *facts, *others)
    return read(history, at)


def test_a_club_keeps_its_lines_from_before_a_withdrawal(
    history: SqliteHistory,
) -> None:
    full = read(history, BEFORE)[101].sides
    at = BEFORE + timedelta(minutes=5)
    games = withdrawn(
        history, at, 13, details(15, 1, 3, "ACTIVE"), line(15, LINES[3][1])
    )
    (one,) = games[101].branches[0]
    assert one.playing == {13}
    assert one.value == {**full[0], 15: {}}
    assert (games[101].sides[0][13], games[101].sides[0][15]) == ({}, LINES[3][1])
    assert (games[101].branches[1], games[102].branches) == ((), ((), ()))

    keep(history, at, details(13, 1, 3, "OUT"))
    under_way = EARLY + timedelta(minutes=30)
    assert read(history, under_way)[101].branches == ((), ())


def test_work_given_out_before_the_withdrawal_is_not_counted_twice(
    history: SqliteHistory,
) -> None:
    full = read(history, BEFORE)[101].sides[0]
    minutes = timedelta(minutes=5)
    keep(
        history,
        BEFORE + minutes,
        details(15, 1, 3, "ACTIVE"),
        line(15, LINES[3][1]),
    )
    assert read(history, BEFORE + minutes)[101].uneven
    # Another change on the club can come between.
    keep(history, BEFORE + 2 * minutes, line(14, {84: 2.5}))
    at = BEFORE + 3 * minutes
    (one,) = withdrawn(history, at, 13)[101].branches[0]
    assert one.value == {**full, 15: {}}

    for settled in (0.0, 1.0):
        assert read(history, at, {13: settled})[101].branches == ((), ())


def test_lines_from_before_bigger_changes_are_not_used(history: SqliteHistory) -> None:
    minutes = timedelta(minutes=5)
    small = {58: 2, 53: 1.5, 42: 18, 43: 0.125}
    rest = {stat: LINES[3][1][stat] - count for stat, count in small.items()}
    keep(history, BEFORE, details(15, 1, 3, "ACTIVE"), line(15, small), line(13, rest))
    at = BEFORE + minutes
    assert withdrawn(history, at, 15, line(13, LINES[3][1]))[101].branches[0]
    # The runner's work has since gone to another.
    at += minutes
    keep(
        history,
        at,
        details(12, 1, 2, "OUT"),
        line(12, None),
        details(16, 1, 2, "ACTIVE"),
        line(16, LINES[2][1]),
    )
    used = [one.playing for one in read(history, at)[101].branches[0]]
    assert frozenset({15}) not in used


def test_two_withdrawn_players_can_each_play_without_the_other(
    history: SqliteHistory,
) -> None:
    minutes = timedelta(minutes=5)
    keep(
        history,
        BEFORE,
        details(15, 1, 3, "ACTIVE"),
        details(16, 1, 3, "ACTIVE"),
        line(13, SHARE),
        line(15, SHARE),
    )
    both = read(history, BEFORE)[101].sides[0]
    taken = {stat: 2 * count for stat, count in SHARE.items()}
    first = withdrawn(history, BEFORE + minutes, 13, line(15, taken))[101].sides[0]
    game = withdrawn(history, BEFORE + 2 * minutes, 15, line(16, taken))[101]

    def lines(*absent: int) -> Mapping[int, Mapping[int, float]]:
        fits = (one.value for one in game.branches[0] if not one.playing & {*absent})
        return next(fits, game.sides[0])

    assert lines() == both
    assert lines(13) == first
    assert lines(15) == both
    assert lines(13, 15) == game.sides[0]


def token(player: int) -> Fact:
    """A backup's line for last week."""
    key = (SEASON, player, WEEK, PERIOD - 1)
    return Fact("projections", key, (json.dumps({0: 0.3, 1: 0.2, 3: 2}),))


def earlier_week(history: SqliteHistory, passer: int, *more: Fact) -> None:
    """Clubs 1 and 2's last game, which `passer` was projected to start for club 1."""
    week, kickoff = PERIOD - 1, EARLY - timedelta(weeks=1)
    lines = {
        club * 10 + digit: stats
        for club in (1, 2)
        for digit, (_, stats) in LINES.items()
        if club * 10 + digit != 11
    } | {passer: LINES[1][1]}
    keep(
        history,
        kickoff - timedelta(hours=1),
        *(details(one, one // 10, LINES.get(one % 10, (1,))[0], None) for one in lines),
        *(
            Fact("projections", (SEASON, one, WEEK, week), (json.dumps(stats),))
            for one, stats in lines.items()
        ),
        scheduled(90, week, kickoff, 1, 2),
        *more,
    )


def quarterbacks(
    history: SqliteHistory,
    *backups: tuple[int, str, float],
    more: tuple[Fact, ...] = (),
) -> None:
    """This week, with each of club 1's backups, his status, and how widely owned he
    is."""
    facts = [details(player, 1, 1, status) for player, status, _ in backups]
    facts += [
        Fact("ownership", (SEASON, player), (json.dumps({"percentOwned": share}),))
        for player, _, share in backups
    ]
    facts.append(Fact("results", (SEASON, 11, PERIOD - 1), (json.dumps({0: 30}),)))
    keep(history, BEFORE, *week_facts(), *facts, *more)


def questionable(history: SqliteHistory) -> GameInput:
    at = BEFORE + timedelta(minutes=5)
    keep(history, at, details(11, 1, 1, "QUESTIONABLE"))
    return read(history, at)[101]


@pytest.mark.parametrize("led_last_week", [11, 15], ids=["starter", "backup"])
def test_the_backup_has_the_passes_where_a_starter_in_doubt_sits(
    tmp_path: Path, led_last_week: int
) -> None:
    history = open_history_store(tmp_path / "history.sqlite3")
    earlier_week(history, led_last_week)
    quarterbacks(history, (15, "ACTIVE", 2.0))
    healthy = read(history, BEFORE)[101]
    # A healthy starter's small chance of sitting is left alone.
    assert healthy.sits[11] > 0
    assert (healthy.branches, healthy.backups) == (((), ()), frozenset())

    game = questionable(history)
    assert 0 < game.sits[11] < 1
    (one,) = game.branches[0]
    assert not one.playing and one.sitting == {11}
    assert one.value[11] == {}
    assert 20 < one.value[15][0] < 40
    others = game.sides[0].keys() - {11, 15}
    assert all(one.value[player] == game.sides[0][player] for player in others)
    assert game.branches[1] == ()
    # Not having played last week does not count against him.
    assert game.backups == {15}
    assert game.sits[15] < 0.1

    assert read(history, EARLY + timedelta(minutes=30))[101].branches == ((), ())


@pytest.mark.parametrize(
    ("backups", "more"),
    [
        ([(15, "ACTIVE", 2.0), (16, "ACTIVE", 0.1)], ()),
        ([(15, "ACTIVE", 0.1), (16, "DOUBTFUL", 50.0)], ()),
        ([(15, "ACTIVE", 0.1), (16, "ACTIVE", 50.0)], (line(15, {0: 2, 3: 12}),)),
        ([(15, "ACTIVE", 0.1), (16, "ACTIVE", 50.0)], (line(15, STARTS),)),
        (
            [(15, "ACTIVE", 0.1), (16, "ACTIVE", 50.0)],
            (
                Fact(
                    "players",
                    (SEASON, 16),
                    ("Player 16", 1, 1, "[20]", "OUT", None, None),
                ),
            ),
        ),
    ],
    ids=["most owned", "not hurt", "projected", "was to start", "not ruled out"],
)
def test_who_backs_up_a_starter(
    tmp_path: Path, backups: list[tuple[int, str, float]], more: tuple[Fact, ...]
) -> None:
    history = open_history_store(tmp_path / "history.sqlite3")
    earlier_week(history, 11)
    quarterbacks(history, *backups, more=more)
    (one,) = questionable(history).branches[0]
    assert one.value[15][0] > 20
    assert one.value[16].get(0, 0) == 0


@pytest.mark.parametrize("led_last_week", [None, 11, 16])
def test_a_backup_espn_had_starting_keeps_the_line_it_gave_him(
    tmp_path: Path, led_last_week: int | None
) -> None:
    history = open_history_store(tmp_path / "history.sqlite3")
    if led_last_week is not None:
        earlier_week(history, led_last_week)
    quarterbacks(history, (15, "ACTIVE", 2.0), more=(line(15, STARTS),))
    (one,) = questionable(history).branches[0]
    assert (one.value[11], one.value[15]) == ({}, STARTS)


@pytest.mark.parametrize("led_last_week", [None, 16], ids=["no record", "another"])
def test_a_starter_nothing_is_known_to_replace_leaves_the_game_alone(
    tmp_path: Path, led_last_week: int | None
) -> None:
    history = open_history_store(tmp_path / "history.sqlite3")
    if led_last_week:
        earlier_week(history, led_last_week, details(11, 1, 1, None), token(11))
    quarterbacks(history, (15, "ACTIVE", 2.0))
    game = questionable(history)
    assert (game.branches, game.backups) == (((), ()), frozenset())


def test_a_club_with_nobody_on_record_costs_only_its_own_game(tmp_path: Path) -> None:
    history = open_history_store(tmp_path / "history.sqlite3")
    empty = [fact for fact in week_facts() if fact not in club_facts(4)]
    keep(history, BEFORE, *empty)
    games = read(history, BEFORE)
    assert games[101].incomplete is None
    assert games[102].incomplete == "C4: no defense is projected"


def test_a_starter_in_doubt_beside_a_withdrawn_teammate(tmp_path: Path) -> None:
    history = open_history_store(tmp_path / "history.sqlite3")
    earlier_week(history, 11)
    backup = details(15, 1, 1, "ACTIVE")
    keep(history, BEFORE, *week_facts(), backup, details(16, 1, 3, "ACTIVE"))
    at = BEFORE + timedelta(minutes=5)
    hurt = details(11, 1, 1, "QUESTIONABLE"), line(16, LINES[3][1])
    branches = withdrawn(history, at, 13, *hurt)[101].branches[0]
    found = {
        (*sorted(one.playing), "without", *sorted(one.sitting)): (
            bool(one.value[13]),
            bool(one.value[15]),
        )
        for one in branches
    }
    assert found == {
        (13, "without", 11): (True, True),
        (13, "without"): (True, False),
        ("without", 11): (False, True),
    }


def test_a_game_that_cannot_be_completed_says_why(history: SqliteHistory) -> None:
    keep(history, BEFORE, line(21, None))
    games = read(history, BEFORE)
    assert games[101].incomplete == "C2: no passer is projected"
    assert games[102].incomplete is None


def test_a_kicker_listed_under_no_club_is_placed(history: SqliteHistory) -> None:
    keep(history, BEFORE, details(24, 0, 5, "ACTIVE"), details(25, 2, 5, "ACTIVE"))
    game = read(history, BEFORE)[101]
    assert (game.sides[1][24], game.sides[1][25]) == ({84: 2}, {})


def test_a_club_with_no_kicker_projected_can_still_be_simulated(
    history: SqliteHistory,
) -> None:
    keep(history, BEFORE, line(14, None), details(15, 1, 3, "OUT"), line(15, EXTRA))
    game = read(history, BEFORE)[101]
    assert (game.incomplete, game.sides[0][14]) == (None, {})
    # A line left on a player ruled out is still dropped.
    assert (game.sides[0][15], game.uneven) == ({}, False)


def test_a_club_espn_left_uneven_can_still_be_simulated(history: SqliteHistory) -> None:
    keep(history, BEFORE, details(15, 1, 3, "ACTIVE"), line(15, EXTRA))
    games = read(history, BEFORE)
    assert (games[101].incomplete, games[101].uneven) == (None, True)
    assert games[101].sides[0][15] == EXTRA
    assert not games[102].uneven


def test_a_game_that_began_before_the_record_has_no_lines(tmp_path: Path) -> None:
    history = open_history_store(tmp_path / "history.sqlite3")
    under_way = EARLY + timedelta(minutes=30)
    assert read(history, under_way) == {}
    keep(history, under_way, *week_facts())
    games = read(history, under_way)
    assert games[101].incomplete is not None and games[101].read_at is None
    assert games[102].incomplete is None
    history.close()
