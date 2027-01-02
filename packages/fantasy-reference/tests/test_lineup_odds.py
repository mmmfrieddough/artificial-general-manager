"""Odds counted for the wrong lineup, side, or runs look as plausible as the right
ones, and a lineup is set on them."""

import json
from collections.abc import Mapping
from datetime import timedelta
from threading import Event, Thread
from typing import Any

import pytest
from fantasy_engine.play_by_play.simulation import BLOCK
from fantasy_reference.lineup_odds import lineup_kind
from fantasy_reference.live_week import LiveWeek
from fantasy_state import NFL_GAME, WEEK, Fact, SqliteHistory, lineup_runner, runner
from fantasy_state.lineup_runner import Answer, Question, Side, Spot
from test_live_week import (
    BEFORE,
    EARLY,
    FIRST,
    LATE,
    LINES,
    ROSTERS,
    STARTS,
    details,
    history,
    line,
    line_so_far,
    play,
    played,
    poll,
    push,
    state,
    withdraw,
)
from test_recorded import LEAGUE_ID, SEASON, held

__all__ = ("history",)

SEATS = {int(slot): count for slot, count in STARTS.items() if slot != "20"}
FITS = {1: (0,), 2: (2,), 3: (4,), 4: (4,), 5: (0,)}
"""The seats a player fits, by the last digit of his id."""

MINE = {11: 20.0, 12: 21.0, 13: 24.0, 33: 23.0}
THEIRS = {31: 20.0, 32: 21.0, 23: 24.0, 24: 19.0}


def side(
    team: int,
    players: Mapping[int, float],
    *,
    locked: Mapping[int, tuple[int, ...]] | None = None,
    starters: tuple[int, ...] | None = None,
) -> Side:
    fixed = locked or {}
    return Side(
        team,
        tuple(
            Spot(
                player,
                fixed.get(player, FITS[player % 10]),
                projection,
                player in fixed,
            )
            for player, projection in players.items()
        ),
        starters,
    )


def ask(week: LiveWeek, mine: Side, theirs: Side, *, search: bool = False) -> Answer:
    """Answered by the service's loop on a thread of its own, as in use."""
    question = Question(SEASON, LEAGUE_ID, 2, SEATS, mine, theirs, search)
    stop = Event()

    def serve() -> None:
        while not stop.is_set():
            runner.work([week.kind, lineup_kind(week)])

    thread = Thread(target=serve)
    thread.start()
    try:
        return lineup_runner.ask(question, seconds=20)
    finally:
        stop.set()
        thread.join()


def of_team_one(result: Mapping[str, Any]) -> float:
    (one,) = result["matchups"]
    chance: float = 1 - one["win_chance"]
    return chance


def under_way(history: SqliteHistory) -> tuple[Side, Side]:
    """The early game in progress, which locks clubs 1 and 2."""
    poll(history, BEFORE)
    push(
        history,
        EARLY + timedelta(minutes=30),
        state(),
        play(1),
        line_so_far(12, {23: 9, 24: 60}),
        line_so_far(23, {53: 4, 42: 70}),
    )
    return (
        side(1, MINE, locked={11: (0,), 12: (2,), 13: (4,)}),
        side(2, THEIRS, locked={23: (4,), 24: ()}),
    )


@pytest.mark.parametrize("live", [False, True], ids=["before kickoff", "under way"])
def test_the_page_s_lineups_get_the_page_s_odds(
    history: SqliteHistory, live: bool
) -> None:
    week = LiveWeek()
    if live:
        mine, theirs = under_way(history)
    else:
        poll(history, BEFORE)
        mine, theirs = side(1, MINE), side(2, THEIRS)
    page = played(week)
    (one,) = page["matchups"]

    answer = ask(week, mine, theirs)
    assert answer.result["win_chance"] == pytest.approx(of_team_one(page), abs=1e-4)
    assert answer.result["projected"] == one["projected"][::-1]
    assert answer.result["games"] == page["games"]
    assert answer.runs == BLOCK

    other = ask(week, theirs, mine).result
    assert other["win_chance"] == pytest.approx(one["win_chance"], abs=1e-4)


def test_a_starter_who_may_sit_is_covered_by_the_bench_as_on_the_page(
    history: SqliteHistory,
) -> None:
    week = LiveWeek()
    poll(history, BEFORE, details(13, 1, 3, "DOUBTFUL"))
    page = played(week)
    assert week._week is not None
    assert 0.5 < week._week.league.sits[13] < 1

    mine, theirs = side(1, MINE), side(2, THEIRS)
    covered = ask(week, mine, theirs).result["win_chance"]
    assert covered == pytest.approx(of_team_one(page), abs=1e-4)

    # With nobody behind him, his seat scores nothing when he sits.
    alone = {player: points for player, points in MINE.items() if player != 33}
    assert ask(week, side(1, alone), theirs).result["win_chance"] < (covered - 0.1)


def test_a_withdrawn_player_counts_as_on_the_page(history: SqliteHistory) -> None:
    week = LiveWeek()
    withdraw(history, line(33, {58: 4, 53: 3, 42: 30}), sits="QUESTIONABLE")
    page = played(week)
    roster = {**MINE, 13: 0.0, 33: 6.0}
    mine, theirs = side(1, roster), side(2, THEIRS)
    best = ask(week, mine, theirs).result["win_chance"]
    assert best == pytest.approx(of_team_one(page), abs=1e-4)

    def chance(*starters: int) -> float:
        named = side(1, roster, starters=starters)
        found: float = ask(week, named, theirs).result["win_chance"]
        return found

    # Naming him starts him only where he plays, which is what the page does.
    assert chance(11, 12, 13) == pytest.approx(best, abs=1e-4)
    assert chance(11, 12, 33) < best
    found = ask(week, side(1, roster, starters=(11, 12, 33)), theirs, search=True)
    assert found.result["likeliest"]["starters"] == [11, 12, 13]


def test_a_withdrawn_player_just_added_can_be_offered(history: SqliteHistory) -> None:
    """The games were last read before the owner added player 13."""
    week = LiveWeek()
    others = {**ROSTERS, 1: [held(11, 0), held(12, 2), held(14, 4), held(33, 20)]}
    poor = line(33, {58: 4, 53: 3, 42: 30})
    withdraw(history, poor, sits="QUESTIONABLE", rosters=others)
    played(week)
    roster = {11: 20.0, 12: 21.0, 13: 0.0, 33: 6.0}
    found = ask(
        week, side(1, roster, starters=(11, 12, 33)), side(2, THEIRS), search=True
    )
    assert found.result["likeliest"]["starters"] == [11, 12, 13]


def test_a_teammate_benched_where_another_plays_is_benched_as_on_the_page(
    history: SqliteHistory,
) -> None:
    """Player 14 is worth a seat only while 13, on no roster here, sits."""
    week = LiveWeek()
    rosters = {
        1: [held(11, 0), held(12, 2), held(33, 4), held(14, 20)],
        2: [held(31, 0), held(32, 2), held(23, 4), held(24, 20)],
    }
    withdraw(history, sits="QUESTIONABLE", rosters=rosters)
    page = played(week)
    mine = {11: 20.0, 12: 21.0, 33: 22.5, 14: 40.5}
    found = ask(week, side(1, mine), side(2, THEIRS)).result
    assert found["win_chance"] == pytest.approx(of_team_one(page), abs=1e-4)
    assert found["projected"] == page["matchups"][0]["projected"][::-1]


def test_a_backup_quarterback_plays_where_the_starter_sits(
    history: SqliteHistory,
) -> None:
    rosters = {**ROSTERS, 1: [*ROSTERS[1], held(15, 20)]}
    backup = details(15, 1, 1)
    last = [
        Fact("projections", (SEASON, club * 10 + digit, WEEK, 1), (json.dumps(stats),))
        for club in (1, 2)
        for digit, (_, stats) in LINES.items()
    ]
    record = {
        "id": 90,
        "scoringPeriodId": 1,
        "homeProTeamId": 1,
        "awayProTeamId": 2,
        "date": int((EARLY - timedelta(weeks=1)).timestamp() * 1000),
        "startTimeTBD": False,
        "validForLocking": True,
    }
    last.append(Fact("nfl_schedule", (SEASON, NFL_GAME, 90), (json.dumps(record),)))
    poll(history, EARLY - timedelta(weeks=1, hours=1), *last, backup, rosters=rosters)
    hurt = details(11, 1, 1, "QUESTIONABLE")
    poll(history, BEFORE, *last, backup, hurt, rosters=rosters)
    week = LiveWeek()
    page = played(week)
    assert week._kept is not None and week._week is not None
    assert week._week.league.sits[15] < 0.1

    kept = week._kept[1]
    (scores,) = kept.scores(str(FIRST))
    absent = kept.filled(0, kept.held())[str(FIRST)].absent
    out = absent[11]
    assert 20 < out.sum() < BLOCK
    assert scores[11][out].max() == 0
    plays = out & ~absent[15]
    assert scores[15][plays].mean() > 10
    assert scores[15][~out].mean() < 1

    mine = {**MINE, 33: 22.0}
    roster = {**mine, 15: 0.0}
    found = ask(week, side(1, roster), side(2, THEIRS)).result
    assert found["win_chance"] == pytest.approx(of_team_one(page), abs=1e-4)
    assert found["projected"] == page["matchups"][0]["projected"][::-1]
    # Named or not, the starter gives way to his backup.
    named = side(1, roster, starters=(11, 12, 13))
    alone = side(1, mine, starters=(11, 12, 13))
    theirs = side(2, THEIRS)
    chance = ask(week, named, theirs).result["projected"][0]
    assert chance > ask(week, alone, theirs).result["projected"][0] + 1


def test_a_search_finds_the_likeliest_of_every_lineup(history: SqliteHistory) -> None:
    week = LiveWeek()
    under_way(history)
    played(week)
    # Clubs 3 and 4 play late, so their players are still open.
    roster = {11: 20.0, 32: 21.0, 42: 20.0, 33: 23.0, 43: 12.0}
    opponent = side(2, {23: 24.0, 24: 19.0}, locked={23: (4,), 24: ()})

    def chance(*starters: int) -> float:
        named = side(1, roster, locked={11: (0,)}, starters=starters)
        found: float = ask(week, named, opponent).result["win_chance"]
        return found

    every = {
        frozenset({runner_, receiver}): chance(11, runner_, receiver)
        for runner_ in (32, 42)
        for receiver in (33, 43)
    }
    free = side(1, roster, locked={11: (0,)})
    found = ask(week, free, opponent, search=True).result

    likeliest = found["likeliest"]
    assert found["tried"] == len(every)
    # The two backs are projected for the same, and either may be the planned one.
    assert found["win_chance"] in every.values()
    assert found["before"] == LATE.timestamp()
    assert sorted(likeliest["starters"] + likeliest["benched"]) == [32, 33, 42, 43]
    # Chosen and measured on halves of the runs, it is close to the best of all.
    assert every[frozenset(likeliest["starters"])] > max(every.values()) - 0.03
    assert likeliest["win_chance"] == found["win_chance"] + likeliest["gain"]


def test_a_highest_projected_starter_certain_to_sit_does_not_crowd_the_search(
    history: SqliteHistory,
) -> None:
    week = LiveWeek()
    poll(history, BEFORE, details(13, 1, 3, "SUSPENSION"))
    played(week)
    assert week._week is not None and week._week.league.sits[13] == 1

    highest = side(1, MINE, starters=(11, 12, 13))
    found = ask(week, highest, side(2, THEIRS), search=True).result
    covered = ask(week, side(1, MINE, starters=(11, 12, 33)), side(2, THEIRS)).result
    assert found["win_chance"] == covered["win_chance"]
    # The late receiver is left for his own kickoff.
    assert found["likeliest"]["starters"] == [11, 12]


def test_a_named_lineup_is_covered_only_by_players_it_left_free(
    history: SqliteHistory,
) -> None:
    week = LiveWeek()
    under_way(history)
    poll(history, EARLY + timedelta(minutes=31), details(33, 3, 3, "DOUBTFUL"))
    played(week)
    locked = {11: (0,), 12: (2,), 13: (4,)}
    theirs = side(2, THEIRS, locked={23: (4,), 24: ()})
    # 13 has started, and the lineup asked about leaves him out.
    left_out = ask(week, side(1, MINE, locked=locked, starters=(11, 12, 33)), theirs)
    without = {player: points for player, points in MINE.items() if player != 13}
    absent = side(1, without, locked={11: (0,), 12: (2,)}, starters=(11, 12, 33))
    assert left_out.result["projected"] == ask(week, absent, theirs).result["projected"]


def test_a_pickup_covers_a_scratch_as_on_the_page(history: SqliteHistory) -> None:
    week = LiveWeek()
    doubtful = details(13, 1, 3, "DOUBTFUL")
    alone = {1: [held(11, 0), held(12, 2), held(13, 4)], 2: ROSTERS[2]}
    roster = {player: points for player, points in MINE.items() if player != 33}
    mine, theirs = side(1, roster), side(2, THEIRS)
    poll(history, BEFORE, doubtful, rosters=alone)
    played(week)
    without = ask(week, mine, theirs).result
    assert without["pickups"] == []

    poll(history, BEFORE + timedelta(minutes=5), doubtful, rosters=alone, pickups=True)
    page = played(week)
    found = ask(week, mine, theirs).result
    assert found["win_chance"] == pytest.approx(of_team_one(page), abs=1e-4)
    assert found["projected"] == page["matchups"][0]["projected"][::-1]
    assert found["win_chance"] > without["win_chance"] + 0.1
    cover = found["pickups"][0]
    assert cover["team"] == 1 and cover["share"] > 0.5
    assert cover["player"] not in {11, 12, 13, 23, 24, 31, 32}


def test_a_question_on_games_that_cannot_be_played_says_why(
    history: SqliteHistory,
) -> None:
    week = LiveWeek()
    mine, theirs = side(1, MINE), side(2, THEIRS)
    runner.work([week.kind])
    with pytest.raises(ValueError, match="not been simulated yet"):
        ask(week, mine, theirs)
    poll(history, BEFORE)
    played(week)
    stranger = side(1, {**MINE, 993: 5.0})
    with pytest.raises(ValueError, match="player 993 is in no game"):
        ask(week, stranger, theirs)
    called_off = state("STATUS_CANCELED", period=2, clock="7:00")
    push(history, BEFORE + timedelta(minutes=5), called_off)
    week.look()
    with pytest.raises(ValueError, match="STATUS_CANCELED"):
        ask(week, mine, theirs)
