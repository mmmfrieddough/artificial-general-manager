"""A pickup the league would refuse reads as cover a team does not have."""

from dataclasses import replace
from datetime import timedelta
from math import inf

import pytest
from fantasy_engine import Position
from fantasy_engine.managers import FINAL_REPORT, Clock, Places
from fantasy_engine.playing_chance import Absence, Health
from fantasy_engine.scoring import ScoringRule as Rule
from fantasy_state import SeasonReads
from fantasy_state.pickups import FIRST_GAME, Pool, week_clock
from season_league import (
    BACKUP,
    BENCH,
    DEFENCE_ON_BYE,
    FREE,
    KICKOFF,
    QB,
    RUN_AT,
    SCORED,
    STARTER,
    WEEK,
    entry,
    reads,
)

RESERVE = 21
LINES = {
    (one, WEEK): {SCORED: points}
    for one, points in ((11, 20.0), (12, 12.0), (21, 15.0), (31, 9.0))
}
LATER = {11: 20.0, 12: 12.0, 21: 15.0, 31: 16.0}


def clock(
    given: SeasonReads | None = None, *, free: bool = True, later: bool = True
) -> Clock:
    given = given or reads()
    held = {e.player.player_id: e.player for r in given.rosters for e in r.entries}
    pool = Pool(
        {**held, FREE.player_id: FREE} if free else held,
        {
            (player, week): {SCORED: points}
            for player, points in LATER.items()
            for week in (4, 5)
        }
        if later
        else {},
    )
    return week_clock(given, WEEK, {SCORED: Rule(1.0)}, LINES, pool)


def with_reserve(
    status: str, *, locked: bool = False, slots: int = 1, limit: int | None = 4
) -> SeasonReads:
    """Team 1 with its starter in an injured reserve slot."""
    given = reads()
    league = given.league
    hurt = replace(STARTER, injury_status=status, roster_locked=locked)
    mine, theirs = given.rosters
    entries = (replace(entry(RESERVE, hurt, 0.0)), *mine.entries[1:])
    return replace(
        given,
        league=replace(
            league,
            roster=replace(
                league.roster,
                lineup_slot_counts={**league.roster.lineup_slot_counts, RESERVE: slots},
                position_limits={1: limit},
            ),
        ),
        rosters=(replace(mine, entries=entries), theirs),
    )


def places(given: SeasonReads | None = None) -> Places:
    return clock(given).places[1]


def test_a_drop_costs_what_the_best_free_agent_would_not_make_up() -> None:
    found = {drop.player_id: drop.costs for drop in places().drops}
    # Two teams start two quarterbacks a week, so the line is the free agent's 16 and
    # only the starter, 4 over it in each of two weeks, is worth more than he is.
    assert found == {11: 8.0, 12: 0.0, DEFENCE_ON_BYE.player_id: 0.0}
    assert [drop.player_id for drop in places().drops][-1] == 11


def test_a_hurt_free_agent_is_worth_the_weeks_he_may_play() -> None:
    given = reads()
    held = {e.player.player_id: e.player for r in given.rosters for e in r.entries}
    # Each has the better of the two weeks once.
    later = {
        (STARTER.player_id, 4): {SCORED: 20.0},
        (STARTER.player_id, 5): {SCORED: 34.0},
        (FREE.player_id, 4): {SCORED: 30.0},
        (FREE.player_id, 5): {SCORED: 20.0},
    }
    pool = Pool({**held, FREE.player_id: FREE}, later)
    hurt = replace(
        pool, health={FREE.player_id: Health(Position.QB, 0.9, Absence.DOUBTFUL)}
    )

    def cost(one: Pool) -> float:
        found = week_clock(given, WEEK, {SCORED: Rule(1.0)}, LINES, one)
        return next(d.costs for d in found.places[1].drops if d.player_id == 11)

    assert cost(pool) == 4
    assert 8 < cost(hurt) < 14


def test_places_are_what_the_roster_has_left() -> None:
    assert (places().open, places().reserve) == (1, 0)
    hurt = places(with_reserve("INJURY_RESERVE", slots=2))
    assert (hurt.open, hurt.reserve) == (2, 1)
    # He takes no active place, so dropping him makes none.
    assert STARTER.player_id not in {drop.player_id for drop in hurt.drops}
    assert STARTER.player_id in hurt.unreserved


def test_a_healthy_player_in_reserve_has_to_come_out_first() -> None:
    healed = places(with_reserve("ACTIVE"))
    assert (healed.open, healed.reserve) == (1, 1)
    assert healed.left > 0
    # Once his game has started he cannot, and blocks every pickup.
    assert places(with_reserve("ACTIVE", locked=True)).left == 0
    # Out of the slot he counts at his position again, beside the other quarterback.
    assert set(healed.room.values()) == {2}


def test_the_league_s_own_limits_hold() -> None:
    given = reads()
    acquisition = given.league.acquisition

    def left(**rule: object) -> int:
        league = replace(given.league, acquisition=replace(acquisition, **rule))  # type: ignore[arg-type]
        first, second = given.teams
        used = replace(first, acquisitions=6, matchup_acquisitions={WEEK: 2})
        return places(replace(given, league=league, teams=(used, second))).left

    assert left(season_acquisition_limit=7) == 1
    assert left(matchup_acquisition_limit=2) == 0
    first, second = given.teams
    locked = replace(first, transaction_locked=True)
    assert places(replace(given, teams=(locked, second))).left == 0
    assert places(with_reserve("OUT", limit=2)).room
    mine, theirs = given.rosters
    kept = replace(mine, entries=(entry(QB, replace(BACKUP, droppable=False), 12.0),))
    assert not places(replace(given, rosters=(kept, theirs))).drops


def test_who_can_be_added_and_when() -> None:
    found = clock()
    (free,) = found.free
    assert (free.player_id, free.starter.projection) == (FREE.player_id, 9.0)
    assert found.kickoffs[FREE.player_id] == KICKOFF.timestamp()
    assert DEFENCE_ON_BYE.player_id not in found.kickoffs
    assert not clock(reads(now=KICKOFF + timedelta(seconds=1))).free
    assert not week_clock(reads(), WEEK, {SCORED: Rule(1.0)}, LINES, None).free


def test_a_league_can_lock_everyone_at_the_first_game() -> None:
    given = reads()
    assert clock(given).deadline == inf
    roster = replace(given.league.roster, lineup_lock=FIRST_GAME)
    first = replace(given, league=replace(given.league, roster=roster))
    assert clock(first).deadline == KICKOFF.timestamp()

    # A game still to come is no use once the week's first has locked everyone.
    (game,) = {game.game_id: game for game in given.nfl.games.values()}.values()
    early = replace(game, kickoff=KICKOFF - timedelta(days=4), home_team_id=90)
    games = {**given.nfl.games, (90, WEEK): early}
    late = replace(first, nfl=replace(given.nfl, games=games), now=RUN_AT)
    assert clock(late).deadline < RUN_AT.timestamp() < KICKOFF.timestamp()
    assert not clock(late).free


@pytest.mark.parametrize("hours", [30, 1])
def test_a_week_read_again_with_nothing_changed_is_the_same_week(hours: int) -> None:
    """Every choice would otherwise be worked out again at each poll."""
    at = KICKOFF - timedelta(hours=hours)
    assert clock(reads(now=at)) == clock(reads(now=at + timedelta(minutes=5)))
    before_report = KICKOFF - timedelta(seconds=FINAL_REPORT + 1)
    assert clock(reads(now=at)) != clock(reads(now=before_report))


def test_a_benched_entry_counts_toward_the_roster() -> None:
    given = reads()
    mine, theirs = given.rosters
    full = replace(mine, entries=(*mine.entries, entry(BENCH, FREE, 9.0)))
    assert clock(replace(given, rosters=(full, theirs)), free=False).places[1].open == 0
