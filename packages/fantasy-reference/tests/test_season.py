"""The season the odds are played out from has to be the league as it stands:
who starts, what a missing projection is worth, and which matchups are already
decided."""

from dataclasses import replace
from datetime import datetime, timedelta

from espn_fantasy import (
    LeagueSchedule,
    Matchup,
    MatchupSide,
    PlayerRead,
    Roster,
    RosterEntry,
    StatKind,
)
from fantasy_engine import Position as EnginePosition
from fantasy_engine import Season, TeamScore, Winner, typical_miss
from fantasy_reference.season import build_season, season_weeks, unsupported
from sample_league import (
    BENCH,
    DEFENCE,
    DENVER,
    KICKOFF,
    QB,
    RUN_AT,
    SCORING_PERIOD,
    league,
    nfl,
    player,
    roster_entry,
    teams,
    weekly_line,
)

FINAL = 5


def side(team_id: int, points: float) -> MatchupSide:
    return MatchupSide(
        team_id=team_id,
        points=points,
        projected_points=None,
        pregame_projected_points=None,
        win_probability=None,
    )


def meeting(
    period: int,
    home: float = 0.0,
    away: float = 0.0,
    winner: str = "UNDECIDED",
) -> Matchup:
    return Matchup(
        matchup_id=period,
        matchup_period=period,
        home=side(1, home),
        away=side(2, away),
        winner=winner,
        playoff_tier="NONE",
    )


def schedule(*matchups: Matchup, current: int = 3) -> LeagueSchedule:
    return LeagueSchedule(
        current_matchup_period=current,
        regular_season_matchup_periods=4,
        scoring_periods={period: (period,) for period in range(1, FINAL + 1)},
        matchups=matchups or (meeting(3), meeting(4)),
        divisions={0: "League Standings"},
    )


STARTER = player(11, "Starting Quarterback")
BACKUP = player(12, "Backup Quarterback")
DEFENCE_ON_BYE = replace(
    player(13, "Bye Defence", pro_team_id=DENVER, eligible_slots=(DEFENCE, BENCH)),
    default_position_id=16,
)
OTHER = player(21, "Other Quarterback")


def figured(entry: RosterEntry, points: float) -> RosterEntry:
    """A roster entry carrying his projection for the current week, as a
    roster read for that week attaches it."""
    return replace(
        entry, projection=weekly_line(StatKind.PROJECTION, SCORING_PERIOD, points)
    )


def rosters() -> tuple[Roster, ...]:
    """The defence on bye carries a projection, as ESPN can give one there."""
    return (
        Roster(
            team_id=1,
            entries=(
                figured(roster_entry(BENCH, STARTER), 20.0),
                figured(roster_entry(QB, BACKUP), 12.0),
                figured(roster_entry(DEFENCE, DEFENCE_ON_BYE), 7.0),
            ),
        ),
        Roster(team_id=2, entries=(figured(roster_entry(QB, OTHER), 15.0),)),
    )


def projected(week: int, **points: float) -> PlayerRead:
    by_name = {"starter": STARTER, "backup": BACKUP, "defence": DEFENCE_ON_BYE}
    by_name["other"] = OTHER
    return PlayerRead(
        players=tuple(
            replace(
                by_name[name], stats=(weekly_line(StatKind.PROJECTION, week, value),)
            )
            for name, value in points.items()
        ),
        scoring_period=week,
        age_seconds=0.0,
    )


def figures() -> dict[int, PlayerRead]:
    return {
        week: projected(week, starter=20.0, backup=12.0, other=15.0)
        for week in season_weeks(schedule(), current_week=SCORING_PERIOD)
    }


def build(
    *,
    on: LeagueSchedule | None = None,
    reads: dict[int, PlayerRead] | None = None,
    held: tuple[Roster, ...] | None = None,
    now: datetime = RUN_AT,
) -> Season:
    return build_season(
        league=league(),
        schedule=schedule() if on is None else on,
        teams=teams("One", "Two"),
        rosters=rosters() if held is None else held,
        figures=figures() if reads is None else reads,
        nfl=nfl(),
        now=now,
    )


def qb(points: float) -> TeamScore:
    return TeamScore(points, typical_miss(EnginePosition.QB, points))


def test_each_team_starts_its_best_lineup_wherever_it_has_set_one() -> None:
    season = build()

    assert season.scores[(4, 1)] == qb(20.0)
    assert season.scores[(4, 2)] == qb(15.0)


def test_a_defence_on_bye_scores_nothing_whatever_espn_projects() -> None:
    season = build()

    assert season.scores[(3, 1)] == qb(20.0)


def test_a_player_espn_projects_nothing_for_scores_nothing() -> None:
    reads = figures()
    reads[4] = projected(4, backup=12.0, other=15.0)

    season = build(reads=reads)

    assert season.scores[(4, 1)] == qb(12.0)


def test_a_settled_matchup_keeps_espn_s_verdict_and_a_past_one_its_points() -> None:
    settled = meeting(1, home=100.0, away=100.0, winner="HOME")
    unsettled = meeting(2, home=90.0, away=95.0)

    season = build(on=schedule(settled, unsettled, meeting(3), meeting(4)))

    assert [(result.period, result.winner) for result in season.played] == [
        (1, Winner.HOME),
        (2, Winner.AWAY),
    ]
    assert [fixture.period for fixture in season.to_play] == [3, 4]


def test_the_current_week_is_read_from_the_rosters_alone() -> None:
    assert season_weeks(schedule(), current_week=SCORING_PERIOD) == (4, 5)


def test_a_matchup_in_play_is_played_from_pregame_projections() -> None:
    in_play = schedule(meeting(3, home=60.0, away=5.0), meeting(4))

    season = build(on=in_play, now=KICKOFF + timedelta(hours=4))

    assert [fixture.period for fixture in season.to_play] == [3, 4]
    # The backup's game has kicked off, locking him in the QB seat.
    assert season.scores[(3, 1)] == qb(12.0)


def test_a_starter_espn_reports_locked_keeps_his_seat_before_kickoff() -> None:
    first, second = rosters()
    locked = Roster(
        team_id=1,
        entries=tuple(
            replace(entry, player=replace(entry.player, lineup_locked=True))
            if entry.player == BACKUP
            else entry
            for entry in first.entries
        ),
    )

    season = build(held=(locked, second))

    assert season.scores[(3, 1)] == qb(12.0)
    assert season.scores[(4, 1)] == qb(20.0)


def test_a_settled_period_is_not_played_out_again() -> None:
    settled = schedule(meeting(3, home=90.0, away=80.0, winner="HOME"), meeting(4))

    season = build(on=settled, now=KICKOFF + timedelta(days=2))
    assert [fixture.period for fixture in season.to_play] == [4]
    assert season.played[-1].winner is Winner.HOME


def test_an_all_play_league_is_refused_before_anything_is_read() -> None:
    assert unsupported(replace(league(), scoring_type="TOTAL_POINTS")) == (
        "the TOTAL_POINTS format ranks on no record"
    )
    assert unsupported(league()) is None
