"""The season is played out from the league as it stands, and an override has
to land in the stage it names: a figure read wrong or an override applied in
the wrong place changes every odd built on it without saying so."""

from dataclasses import replace
from datetime import datetime, timedelta

import pytest
from espn_fantasy import LeagueSchedule, PlayerRead, Roster
from fantasy_engine import Position, TeamScore, Winner, matchup_chance, typical_miss
from fantasy_state import (
    Overrides,
    SeasonStages,
    season_stages,
    season_weeks,
    unsupported,
)
from season_league import (
    BACKUP,
    KICKOFF,
    QB,
    RUN_AT,
    STARTER,
    WEEK,
    entry,
    figures,
    league,
    meeting,
    player,
    projected,
    reads,
    rosters,
    schedule,
    teams,
)


def qb(points: float) -> TeamScore:
    return TeamScore(points, typical_miss(Position.QB, points))


def staged(
    overrides: Overrides | None = None,
    *,
    on: LeagueSchedule | None = None,
    weekly: dict[int, PlayerRead] | None = None,
    held: tuple[Roster, ...] | None = None,
    now: datetime = RUN_AT,
) -> SeasonStages:
    return season_stages(reads(on=on, weekly=weekly, held=held, now=now), overrides)


def test_each_team_starts_its_best_lineup_wherever_it_has_set_one() -> None:
    scores = staged().scores

    assert scores[(4, 1)] == qb(20.0)
    assert scores[(4, 2)] == qb(15.0)


def test_a_defence_on_bye_scores_nothing_whatever_espn_projects() -> None:
    assert staged().scores[(3, 1)] == qb(20.0)


def test_a_player_espn_projects_nothing_for_scores_nothing() -> None:
    weekly = figures()
    weekly[4] = projected(4, backup=12.0, other=15.0)

    assert staged(weekly=weekly).scores[(4, 1)] == qb(12.0)


def test_a_settled_matchup_keeps_espn_s_verdict_and_a_past_one_its_points() -> None:
    settled = meeting(1, home=100.0, away=100.0, winner="HOME")
    unsettled = meeting(2, home=90.0, away=95.0)

    season = staged(on=schedule(settled, unsettled, meeting(3), meeting(4))).season

    assert [(result.period, result.winner) for result in season.played] == [
        (1, Winner.HOME),
        (2, Winner.AWAY),
    ]
    assert [fixture.period for fixture in season.to_play] == [3, 4]


def test_the_current_week_is_read_from_the_rosters_alone() -> None:
    assert season_weeks(schedule(), current_week=WEEK) == (4, 5)


def test_a_matchup_in_play_is_played_from_pregame_projections() -> None:
    in_play = schedule(meeting(3, home=60.0, away=5.0), meeting(4))

    stages = staged(on=in_play, now=KICKOFF + timedelta(hours=4))

    assert [fixture.period for fixture in stages.season.to_play] == [3, 4]
    # The backup's game has kicked off, locking him in the QB seat.
    assert stages.scores[(3, 1)] == qb(12.0)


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

    scores = staged(held=(locked, second)).scores

    assert scores[(3, 1)] == qb(12.0)
    assert scores[(4, 1)] == qb(20.0)


def test_a_settled_period_is_not_played_out_again() -> None:
    settled = schedule(meeting(3, home=90.0, away=80.0, winner="HOME"), meeting(4))

    season = staged(on=settled, now=KICKOFF + timedelta(days=2)).season

    assert [fixture.period for fixture in season.to_play] == [4]
    assert season.played[-1].winner is Winner.HOME


def test_an_all_play_league_is_refused_before_anything_is_read() -> None:
    assert unsupported(replace(league(), scoring_type="TOTAL_POINTS")) == (
        "the TOTAL_POINTS format ranks on no record"
    )
    assert unsupported(league()) is None


def test_a_set_projection_replaces_espn_s_for_that_week_alone() -> None:
    stages = staged(Overrides(projections={(BACKUP.player_id, 4): 25.0}))

    assert stages.scores[(4, 1)] == qb(25.0)
    assert stages.scores[(5, 1)] == qb(20.0)
    (backup,) = (
        player
        for player in stages.players
        if player.player == BACKUP and player.week == 4
    )
    assert (backup.projection, backup.projection_set) == (25.0, True)


def test_a_player_set_to_sit_scores_nothing_and_gives_up_his_seat() -> None:
    stages = staged(Overrides(plays={(STARTER.player_id, 4): False}))

    assert stages.scores[(4, 1)] == qb(12.0)
    (lineup,) = (
        lineup for lineup in stages.lineups if (lineup.team_id, lineup.week) == (1, 4)
    )
    assert [player.player for player in lineup.starters] == [BACKUP]


def test_a_player_set_to_play_is_no_longer_ruled_out_by_his_designation() -> None:
    out = replace(STARTER, injury_status="OUT")

    assert staged(held=rosters(out)).scores[(3, 1)] == qb(12.0)
    playing = staged(Overrides(plays={(out.player_id, WEEK): True}), held=rosters(out))
    assert playing.scores[(3, 1)] == qb(20.0)


def test_an_override_for_a_player_on_no_roster_is_refused() -> None:
    with pytest.raises(ValueError, match="player 999 is on no roster in week 4"):
        staged(Overrides(projections={(999, 4): 10.0}))


def test_a_game_s_chance_comes_from_both_teams_scores() -> None:
    stages = staged()

    (game,) = (game for game in stages.games if game.matchup_period == 4)
    assert game.home_win_chance == matchup_chance(qb(20.0), qb(15.0))
    assert not game.set


def test_a_set_chance_reaches_its_game_and_the_season_from_either_side() -> None:
    stages = staged(Overrides(chances={(4, 2): 0.75}))

    (game,) = (game for game in stages.games if game.matchup_period == 4)
    assert (game.home, game.home_win_chance, game.set) == (1, 0.25, True)
    assert stages.season.chances == {(4, 2): 0.75}


def test_a_playoff_period_takes_a_set_chance_before_its_matchups_are_known() -> None:
    assert staged(Overrides(chances={(5, 1): 1.0})).season.chances == {(5, 1): 1.0}


def test_a_set_chance_for_a_matchup_already_decided_is_refused() -> None:
    settled = schedule(meeting(3, home=90.0, away=80.0, winner="HOME"), meeting(4))

    with pytest.raises(ValueError, match="team 1 has no matchup still to be played"):
        staged(Overrides(chances={(3, 1): 0.5}), on=settled)


def settled() -> LeagueSchedule:
    """The regular season over, so ESPN's seeds stand."""
    return schedule(
        meeting(3, home=90.0, away=80.0, winner="HOME"),
        meeting(4, home=90.0, away=80.0, winner="HOME"),
    )


def test_a_set_chance_for_a_team_not_in_the_league_is_refused() -> None:
    with pytest.raises(ValueError, match="team 99 is not in this league"):
        staged(Overrides(chances={(5, 99): 1.0}))


def test_a_playoff_chance_for_a_seed_outside_the_field_is_refused() -> None:
    one_team_field = replace(
        reads(on=settled()), league=replace(league(), playoff_team_count=1)
    )

    with pytest.raises(ValueError, match="team 2 has no matchup still to be played"):
        season_stages(one_team_field, Overrides(chances={(5, 2): 1.0}))


def test_a_playoff_chance_after_the_team_was_knocked_out_is_refused() -> None:
    two_rounds = replace(
        schedule(
            meeting(3, home=90.0, away=80.0, winner="HOME"),
            meeting(4, home=90.0, away=80.0, winner="HOME"),
            meeting(5, home=110.0, away=100.0, winner="HOME"),
        ),
        scoring_periods={period: (period,) for period in range(1, 7)},
    )

    with pytest.raises(ValueError, match="team 2 has no matchup still to be played"):
        staged(Overrides(chances={(6, 2): 1.0}), on=two_rounds)


def test_a_first_round_chance_for_a_seed_with_a_bye_is_refused() -> None:
    """A three-team field gives its first seed the first round off."""
    third = replace(teams()[1], team_id=3, playoff_seed=3)
    three_teams = replace(
        reads(
            on=settled(),
            held=(*rosters(), Roster(3, (entry(QB, player(31, "Third"), 14.0),))),
        ),
        league=replace(league(), playoff_team_count=3),
        teams=(*teams(), third),
    )

    with pytest.raises(ValueError, match="team 1 has no matchup still to be played"):
        season_stages(three_teams, Overrides(chances={(5, 1): 1.0}))
    assert season_stages(three_teams, Overrides(chances={(5, 2): 1.0}))


def test_a_matchup_with_no_score_is_refused_rather_than_failing() -> None:
    """A period the schedule lists no weeks for has no lineups to score."""
    unmapped = replace(
        schedule(),
        scoring_periods={period: (period,) for period in (1, 2, 3, 5)},
    )

    with pytest.raises(ValueError, match="no score for team 1 in period 4"):
        staged(on=unmapped)
