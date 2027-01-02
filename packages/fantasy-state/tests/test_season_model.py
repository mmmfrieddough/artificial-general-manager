"""The season is played out from the league as it stands, and an override has
to land in the stage it names: a figure read wrong or an override applied in
the wrong place changes every odd built on it without saying so."""

from dataclasses import replace
from datetime import datetime, timedelta

import pytest
from espn_fantasy import (
    LeagueSchedule,
    Matchup,
    NflGame,
    NflSeasonSchedule,
    Player,
    Roster,
    Transaction,
    TransactionItem,
)
from fantasy_engine import Position, TeamScore, Winner, matchup_chance, typical_miss
from fantasy_engine.game_season import GameSeason
from fantasy_engine.playing_chance import Absence, Health
from fantasy_engine.scoring import ScoringRule as Rule
from fantasy_state import (
    Overrides,
    SeasonReads,
    SeasonStages,
    Trade,
    season_stages,
    under_review,
    unsupported,
)
from season_league import (
    BACKUP,
    BUFFALO,
    DEFENCE_ON_BYE,
    DENVER,
    FREE,
    KICKOFF,
    MIAMI,
    OTHER,
    RUN_AT,
    SCORED,
    STARTER,
    WEEK,
    carrying,
    figures,
    league,
    meeting,
    nfl,
    reads,
    rosters,
    schedule,
)


def qb(points: float) -> TeamScore:
    return TeamScore(points, typical_miss(Position.QB, points))


def staged(
    overrides: Overrides | None = None,
    *,
    on: LeagueSchedule | None = None,
    weekly: tuple[Player, ...] | None = None,
    held: tuple[Roster, ...] | None = None,
    unrostered: tuple[Player, ...] = (),
    now: datetime = RUN_AT,
) -> SeasonStages:
    return season_stages(
        reads(on=on, weekly=weekly, held=held, unrostered=unrostered, now=now),
        overrides,
    )


def backup_locked() -> tuple[Roster, ...]:
    """The rosters with ESPN reporting the backup locked in team 1's
    quarterback seat."""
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
    return locked, second


def settled(*after: Matchup) -> LeagueSchedule:
    """Week 3's matchup settled, with week 4's still to play unless `after`
    settles it too."""
    return schedule(
        meeting(3, home=90.0, away=80.0, winner="HOME"), *(after or (meeting(4),))
    )


def test_each_team_starts_its_best_lineup_wherever_it_has_set_one() -> None:
    scores = staged().season.scores

    assert scores[(4, 1)] == qb(20.0)
    assert scores[(4, 2)] == qb(15.0)


def test_a_defence_on_bye_scores_nothing_whatever_espn_projects() -> None:
    assert staged().season.scores[(3, 1)] == qb(20.0)


def test_a_player_espn_projects_nothing_for_scores_nothing() -> None:
    weekly = figures(skipping={(STARTER.player_id, 4)})

    assert staged(weekly=weekly).season.scores[(4, 1)] == qb(12.0)


def test_a_scoring_rule_set_rescores_every_line_by_its_stats() -> None:
    """The starter's later lines also carry two touchdowns the league scores
    nothing for."""
    touchdowns = 43
    weekly = tuple(
        replace(
            one,
            stats=tuple(
                replace(line, components={**line.components, touchdowns: 2.0})
                for line in one.stats
            ),
        )
        if one.player_id == STARTER.player_id
        else one
        for one in figures()
    )

    assert staged(weekly=weekly).season.scores[(4, 1)] == qb(20.0)
    scored = staged(Overrides(scoring={touchdowns: Rule(6.0)}), weekly=weekly)
    assert scored.season.scores[(4, 1)] == qb(32.0)
    assert scored.season.scores[(4, 2)] == qb(15.0)
    # The current week's lines come with the rosters, and are scored the same.
    halved = staged(Overrides(scoring={SCORED: Rule(0.5)})).season.scores
    assert (halved[(WEEK, 1)], halved[(4, 1)]) == (qb(10.0), qb(10.0))


def test_a_settled_matchup_keeps_espn_s_verdict_and_a_past_one_its_points() -> None:
    settled = meeting(1, home=100.0, away=100.0, winner="HOME")
    unsettled = meeting(2, home=90.0, away=95.0)

    season = staged(on=schedule(settled, unsettled, meeting(3), meeting(4))).season

    assert [(result.period, result.winner) for result in season.played] == [
        (1, Winner.HOME),
        (2, Winner.AWAY),
    ]
    assert [fixture.period for fixture in season.to_play] == [3, 4]


def test_a_matchup_from_before_the_league_began_is_no_game() -> None:
    """ESPN leaves period 1 unscored in a league whose first week is 2, so the
    other three settling is the whole regular season and fixes its seeds."""
    on = schedule(
        meeting(1),
        meeting(2, home=90.0, away=80.0, winner="HOME"),
        meeting(3, home=90.0, away=80.0, winner="HOME"),
        meeting(4, home=90.0, away=80.0, winner="HOME"),
    )
    late = replace(reads(on=on), league=replace(league(), first_scoring_period=2))

    season = season_stages(late).season

    assert [result.period for result in season.played] == [2, 3, 4]
    assert season.seeds is not None


def test_a_matchup_in_play_is_played_from_pregame_projections() -> None:
    in_play = schedule(meeting(3, home=60.0, away=5.0), meeting(4))

    stages = staged(on=in_play, now=KICKOFF + timedelta(hours=4))

    assert [fixture.period for fixture in stages.season.to_play] == [3, 4]
    # The backup's game has kicked off, locking him in the QB seat.
    assert stages.season.scores[(3, 1)] == qb(12.0)


def test_a_starter_espn_reports_locked_keeps_his_seat_before_kickoff() -> None:

    scores = staged(held=backup_locked()).season.scores

    assert scores[(3, 1)] == qb(12.0)
    assert scores[(4, 1)] == qb(20.0)


def test_a_settled_period_is_not_played_out_again() -> None:
    season = staged(on=settled(), now=KICKOFF + timedelta(days=2)).season

    assert [fixture.period for fixture in season.to_play] == [4]
    assert season.played[-1].winner is Winner.HOME


def test_an_all_play_league_is_refused_before_anything_is_read() -> None:
    assert unsupported(replace(league(), scoring_type="TOTAL_POINTS")) == (
        "the TOTAL_POINTS format ranks on no record"
    )
    assert unsupported(league()) is None


def test_a_set_projection_replaces_espn_s_for_that_week_alone() -> None:
    stages = staged(Overrides(projections={(BACKUP.player_id, 4): 25.0}))

    assert stages.season.scores[(4, 1)] == qb(25.0)
    assert stages.season.scores[(5, 1)] == qb(20.0)
    (backup,) = (
        player
        for player in stages.players
        if player.player == BACKUP and player.week == 4
    )
    assert (backup.projection, backup.projection_set) == (25.0, True)


def test_a_player_set_to_sit_scores_nothing_and_gives_up_his_seat() -> None:
    stages = staged(Overrides(plays={(STARTER.player_id, 4): False}))

    assert stages.season.scores[(4, 1)] == qb(12.0)
    (lineup,) = (
        lineup for lineup in stages.lineups if (lineup.team_id, lineup.week) == (1, 4)
    )
    assert [player.player for player in lineup.starters] == [BACKUP]


def test_a_player_set_to_play_is_no_longer_ruled_out_by_his_designation() -> None:
    out = replace(STARTER, injury_status="OUT")

    assert staged(held=rosters(out)).season.scores[(3, 1)] == qb(12.0)
    playing = staged(Overrides(plays={(out.player_id, WEEK): True}), held=rosters(out))
    assert playing.season.scores[(3, 1)] == qb(20.0)


def test_a_player_set_to_play_in_a_week_espn_pulled_scores_its_earlier_figure() -> None:
    weekly = figures(skipping={(STARTER.player_id, 4)})
    pulled = replace(
        reads(weekly=weekly), if_plays={(STARTER.player_id, 4): {SCORED: 18.0}}
    )

    # The pulled week counts as nothing until he is set to play it.
    assert season_stages(pulled, None).season.scores[(4, 1)] == qb(12.0)
    playing = season_stages(pulled, Overrides(plays={(STARTER.player_id, 4): True}))
    assert playing.season.scores[(4, 1)] == qb(18.0)


def test_a_player_traded_scores_for_his_new_team_from_the_week_set() -> None:
    scores = staged(
        Overrides(rosters={(STARTER.player_id, week): 2 for week in (4, 5)})
    ).season.scores

    assert scores[(WEEK, 1)] == qb(20.0)
    assert scores[(4, 1)] == qb(12.0)
    assert scores[(4, 2)] == qb(20.0)


def test_a_player_dropped_gives_up_his_seat_to_the_rest_of_the_roster() -> None:
    stages = staged(Overrides(rosters={(STARTER.player_id, 4): None}))

    assert stages.season.scores[(4, 1)] == qb(12.0)
    assert (STARTER.player_id, 4) not in {
        (player.player.player_id, player.week) for player in stages.players
    }


def test_a_player_picked_up_is_projected_from_his_own_read() -> None:
    weeks = (WEEK, 4, 5)

    scores = staged(
        Overrides(rosters={(FREE.player_id, week): 2 for week in weeks}),
        unrostered=(carrying(FREE, 30.0, WEEK),),
    ).season.scores

    assert scores[(WEEK, 2)] == qb(30.0)
    assert scores[(4, 2)] == qb(30.0)


def test_a_move_waits_out_a_week_whose_game_has_locked() -> None:
    """Every quarterback's game has kicked off, the backup's with him in team
    1's seat."""
    weeks = (WEEK, 4)
    moves = {(BACKUP.player_id, week): 2 for week in weeks}
    moves |= {(FREE.player_id, week): 1 for week in weeks}

    stages = staged(
        Overrides(rosters=moves),
        unrostered=(carrying(FREE, 30.0, WEEK),),
        now=KICKOFF + timedelta(hours=4),
    )

    assert stages.season.scores[(WEEK, 1)] == qb(12.0)
    assert {
        (player.player.player_id, player.week, player.team_id)
        for player in stages.players
        if player.player.player_id in (BACKUP.player_id, FREE.player_id)
        and player.week in weeks
    } == {(BACKUP.player_id, WEEK, 1), (BACKUP.player_id, 4, 2), (FREE.player_id, 4, 1)}


def test_a_team_left_with_nobody_scores_nothing() -> None:
    scores = staged(Overrides(rosters={(OTHER.player_id, 4): 1})).season.scores

    assert scores[(4, 2)] == TeamScore(0.0, 0.0)


def test_a_value_set_for_a_week_he_spends_on_no_roster_stands() -> None:
    stages = staged(
        Overrides(
            rosters={(FREE.player_id, 4): 2, (FREE.player_id, 5): None},
            projections={(FREE.player_id, week): 25.0 for week in (WEEK, 4, 5)},
        ),
        unrostered=(carrying(FREE, 30.0, WEEK),),
    )

    assert stages.season.scores[(4, 2)] == qb(25.0)
    assert stages.season.scores[(5, 2)] == qb(15.0)


def test_a_set_lineup_starts_whom_it_names_in_the_weeks_set() -> None:
    stages = staged(Overrides(lineups={(1, 4): frozenset({BACKUP.player_id})}))

    assert stages.season.scores[(4, 1)] == qb(12.0)
    assert stages.season.scores[(5, 1)] == qb(20.0)
    assert {
        (lineup.week, lineup.set) for lineup in stages.lineups if lineup.team_id == 1
    } == {(WEEK, False), (4, True), (5, False)}


def test_a_player_whose_game_has_locked_keeps_the_seat_he_has() -> None:
    """Both quarterbacks' game has kicked off, the backup's with him in the
    seat and the starter's with him on the bench."""
    stages = staged(
        Overrides(lineups={(1, WEEK): frozenset({STARTER.player_id})}),
        now=KICKOFF + timedelta(hours=4),
    )

    assert stages.season.scores[(WEEK, 1)] == qb(12.0)


def test_a_starter_set_who_is_off_the_team_that_week_does_not_start() -> None:
    scores = staged(
        Overrides(
            rosters={(STARTER.player_id, 5): 2},
            lineups={(1, 5): frozenset({STARTER.player_id})},
        )
    ).season.scores

    assert scores[(5, 1)] == TeamScore(0.0, 0.0)


def test_a_starter_set_cannot_take_a_seat_a_locked_player_holds() -> None:
    stages = staged(
        Overrides(lineups={(1, WEEK): frozenset({STARTER.player_id})}),
        held=backup_locked(),
    )

    assert stages.season.scores[(WEEK, 1)] == qb(12.0)


@pytest.mark.parametrize(
    ("overrides", "said"),
    [
        (Overrides(rosters={(STARTER.player_id, 2): 2}), "week 2 is not one"),
        (Overrides(plays={(STARTER.player_id, 2): False}), "week 2 is not one"),
        (Overrides(rosters={(STARTER.player_id, 4): 9}), "team 9 is not in this"),
        (Overrides(rosters={(999, 4): None}), "player 999 is on no roster, as read"),
        (Overrides(projections={(999, 4): 10.0}), "player 999 is on no roster"),
        (Overrides(rosters={(999, 4): 2}), "ESPN returned no player 999"),
        (Overrides(lineups={(1, 2): frozenset()}), "week 2 is not one"),
        (Overrides(lineups={(9, 4): frozenset()}), "team 9 is not in this"),
        (
            Overrides(lineups={(1, 4): frozenset({OTHER.player_id})}),
            "player 21 is never on team 1, as read or as set",
        ),
        (
            Overrides(trades=(Trade({999: 2}, accepted_at=RUN_AT),)),
            "player 999 is on no roster as read, and a trade moves only",
        ),
        (
            Overrides(trades=(Trade({STARTER.player_id: 9}, accepted_at=RUN_AT),)),
            "team 9 is not in this league",
        ),
        (Overrides(vetoed=frozenset({"t9"})), "no trade under review is t9"),
    ],
)
def test_a_set_value_that_matches_nothing_is_refused(
    overrides: Overrides, said: str
) -> None:
    with pytest.raises(ValueError, match=said):
        staged(overrides)


SWAP = {STARTER.player_id: 2, OTHER.player_id: 1}
"""The starter and the other team's quarterback traded for each other."""


def held_by(stages: SeasonStages, week: int) -> dict[int, int]:
    """Each player's team in a week."""
    return {
        player.player.player_id: player.team_id
        for player in stages.players
        if player.week == week
    }


def test_a_trade_lands_in_the_week_its_review_ends_before_every_kickoff() -> None:
    """A day's review from the run ends before Sunday's game."""
    trade = Trade(SWAP | {BACKUP.player_id: None}, accepted_at=RUN_AT)

    stages = staged(Overrides(trades=(trade,)))

    for week in (WEEK, 4, 5):
        assert stages.season.scores[(week, 1)] == qb(15.0)
        assert stages.season.scores[(week, 2)] == qb(20.0)
        assert BACKUP.player_id not in held_by(stages, week)


def test_a_trade_whose_review_outlasts_a_kickoff_waits_for_the_next_week() -> None:
    trade = Trade(SWAP, accepted_at=KICKOFF - timedelta(hours=1))

    scores = staged(Overrides(trades=(trade,))).season.scores

    assert (scores[(WEEK, 1)], scores[(WEEK, 2)]) == (qb(20.0), qb(15.0))
    assert (scores[(4, 1)], scores[(4, 2)]) == (qb(15.0), qb(20.0))


def test_a_trade_under_review_plays_out_unless_set_vetoed() -> None:
    reviewing = replace(
        reads(),
        trades=(
            Trade(SWAP, processed_at=RUN_AT + timedelta(hours=1), transaction_id="t1"),
        ),
    )

    played = season_stages(reviewing, None)
    vetoed = season_stages(reviewing, Overrides(vetoed=frozenset({"t1"})))

    assert played.season.scores[(4, 2)] == qb(20.0)
    assert vetoed.season.scores[(4, 2)] == qb(15.0)


def test_a_player_traded_twice_follows_each_trade_from_where_it_lands() -> None:
    back = Trade(
        {STARTER.player_id: 1, OTHER.player_id: 2},
        accepted_at=KICKOFF + timedelta(days=1),
    )

    stages = staged(Overrides(trades=(Trade(SWAP, accepted_at=RUN_AT), back)))

    assert held_by(stages, WEEK)[STARTER.player_id] == 2
    assert held_by(stages, 4)[STARTER.player_id] == 1


def test_a_roster_set_after_a_trade_moves_the_player_on_from_his_new_team() -> None:
    stages = staged(
        Overrides(
            trades=(Trade(SWAP, accepted_at=RUN_AT),),
            rosters={(STARTER.player_id, 5): None},
            lineups={(2, 4): frozenset({STARTER.player_id})},
        )
    )

    assert stages.season.scores[(4, 2)] == qb(20.0)
    assert stages.season.scores[(5, 2)] == TeamScore(0.0, 0.0)


def with_games(*games: NflGame) -> NflSeasonSchedule:
    """The schedule with games added beside Buffalo's week 3 one."""
    base = nfl()
    added = {
        (team_id, game.scoring_period): game
        for game in games
        for team_id in (game.home_team_id, game.away_team_id)
    }
    return replace(base, games={**base.games, **added})


def game(week: int, home: int, away: int, kickoff: datetime) -> NflGame:
    return NflGame(
        game_id=400 + week,
        scoring_period=week,
        home_team_id=home,
        away_team_id=away,
        kickoff=kickoff,
        valid_for_locking=True,
    )


def test_a_trade_lands_only_in_a_week_one_of_its_players_plays() -> None:
    """Denver has its bye in week 3 and plays in week 4 before the trade is
    processed, so the trade holds from week 5."""
    week_4 = KICKOFF + timedelta(days=7)
    trade = Trade(
        {DEFENCE_ON_BYE.player_id: 2}, processed_at=week_4 + timedelta(hours=1)
    )

    stages = season_stages(
        replace(reads(), nfl=with_games(game(4, DENVER, MIAMI, week_4))),
        Overrides(trades=(trade,)),
    )

    assert held_by(stages, 4)[DEFENCE_ON_BYE.player_id] == 1
    assert held_by(stages, 5)[DEFENCE_ON_BYE.player_id] == 2


def test_a_review_past_a_game_played_this_period_waits_only_for_its_end() -> None:
    """Accepted the day after Buffalo's week 3 game under a three-day review,
    whose end falls after Buffalo's next game: the trade waits for week 3's
    end, and so lands in week 4."""
    longer = replace(league(), trade=replace(league().trade, review_window_hours=72))
    early_week_4 = datetime(2026, 10, 1, 0, 15, tzinfo=KICKOFF.tzinfo)
    trade = Trade(SWAP, accepted_at=KICKOFF + timedelta(days=1))

    stages = season_stages(
        replace(
            reads(),
            league=longer,
            nfl=with_games(game(4, BUFFALO, MIAMI, early_week_4)),
        ),
        Overrides(trades=(trade,)),
    )

    assert held_by(stages, 4)[STARTER.player_id] == 2


def test_a_player_a_trade_drops_does_not_hold_it_back() -> None:
    """Denver plays twelve hours into the trade's day of review, but only the
    quarterbacks the trade exchanges decide when it lands."""
    denver = game(WEEK, DENVER, MIAMI, RUN_AT + timedelta(hours=12))
    trade = Trade(SWAP | {DEFENCE_ON_BYE.player_id: None}, accepted_at=RUN_AT)

    stages = season_stages(
        replace(
            reads(), nfl=replace(nfl(), games={**nfl().games, (DENVER, WEEK): denver})
        ),
        Overrides(trades=(trade,)),
    )

    assert held_by(stages, WEEK)[STARTER.player_id] == 2
    assert DEFENCE_ON_BYE.player_id not in held_by(stages, WEEK)


def test_a_player_a_trade_brings_takes_the_seat_left_open() -> None:
    """The starter arrives to the quarterback seat team 2's quarterback left,
    and the other quarterback to team 1's bench, its seat being filled."""
    stages = staged(
        Overrides(
            trades=(Trade(SWAP, accepted_at=RUN_AT),),
            lineups={(1, 4): None, (2, 4): None},
        )
    )

    assert stages.season.scores[(4, 1)] == qb(12.0)
    assert stages.season.scores[(4, 2)] == qb(20.0)


def test_a_player_whose_game_began_after_the_trade_landed_keeps_his_seat() -> None:
    reviewing = replace(
        reads(now=KICKOFF + timedelta(hours=4)),
        trades=(
            Trade(SWAP, processed_at=KICKOFF - timedelta(hours=1), transaction_id="t1"),
        ),
    )

    assert season_stages(reviewing, None).season.scores[(WEEK, 2)] == qb(20.0)


def outstanding(stage: str, *items: TransactionItem) -> Transaction:
    return Transaction(
        transaction_id=stage,
        team_id=1,
        member_id=None,
        stage=stage,
        status="PENDING",
        execution_type="EXECUTE",
        scoring_period=WEEK,
        bid_amount=0,
        is_league_manager=False,
        proposed_at=RUN_AT,
        expires_at=None,
        accepted_at=RUN_AT,
        processed_at=RUN_AT + timedelta(days=1),
        related_transaction_id=None,
        team_responses={},
        items=items,
    )


def moved(player_id: int, to_team_id: int, action: str = "TRADE") -> TransactionItem:
    return TransactionItem(
        player_id=player_id,
        action=action,
        from_team_id=1,
        to_team_id=to_team_id,
        from_lineup_slot_id=20,
        to_lineup_slot_id=20,
    )


def test_trades_under_review_are_the_accepted_ones_outstanding() -> None:
    accepted = outstanding("TRADE_ACCEPT", moved(11, 2), moved(12, 0, "DROP"))

    (trade,) = under_review([accepted, outstanding("TRADE_PROPOSAL", moved(11, 2))])

    assert trade == Trade(
        {11: 2, 12: None},
        accepted_at=RUN_AT,
        processed_at=RUN_AT + timedelta(days=1),
        transaction_id="TRADE_ACCEPT",
    )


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
    with pytest.raises(ValueError, match="team 1 has no matchup still to be played"):
        staged(Overrides(chances={(3, 1): 0.5}), on=settled())


def test_a_set_chance_for_a_team_not_in_the_league_is_refused() -> None:
    with pytest.raises(ValueError, match="team 99 is not in this league"):
        staged(Overrides(chances={(5, 99): 1.0}))


def test_a_matchup_with_no_score_is_refused_rather_than_failing() -> None:
    """A period the schedule lists no weeks for has no lineups to score."""
    unmapped = replace(
        schedule(),
        scoring_periods={period: (period,) for period in (1, 2, 3, 5)},
    )

    with pytest.raises(ValueError, match="no score for team 1 in period 4"):
        staged(on=unmapped)


def standing(starter: Health, on: SeasonReads | None = None) -> SeasonStages:
    return season_stages(
        replace(on or reads(), health={STARTER.player_id: starter}), None
    )


def test_a_starter_who_may_sit_is_covered_by_his_backup() -> None:
    """20 points against a backup's 12, at even odds."""
    score = standing(Health(Position.QB, 0.5, Absence.QUESTIONABLE)).season.scores[
        (WEEK, 1)
    ]

    assert score.mean == pytest.approx(16.0, abs=0.7)
    assert score.spread > qb(16.0).spread


def test_a_healthy_starter_is_discounted_by_little() -> None:
    score = standing(Health(Position.QB)).season.scores[(WEEK, 1)]

    assert 19.0 < score.mean <= 20.0


def test_a_reserve_minimum_leaves_the_backup_starting() -> None:
    on_reserve = Health(Position.QB, 1.0, Absence.RESERVE, reserve_games=4)

    assert standing(on_reserve).season.scores[(4, 1)] == qb(12.0)


def test_only_a_hurt_player_gets_back_a_week_espn_pulled() -> None:
    pulled = replace(
        reads(weekly=figures(skipping={(STARTER.player_id, 4)})),
        if_plays={(STARTER.player_id, 4): {SCORED: 20.0}},
    )
    hurt = standing(Health(Position.QB, 0.5, Absence.OUT), pulled)
    benched = standing(Health(Position.QB), pulled)

    # He misses it 0.5 x 0.62 + 0.5 x 0.10 of the time, and his backup scores 12.
    assert hurt.season.scores[(4, 1)].mean == pytest.approx(20 - 8 * 0.36, abs=0.8)
    assert benched.season.scores[(4, 1)].mean == pytest.approx(12.0)


def test_a_player_set_to_play_is_in_no_doubt() -> None:
    doubted = replace(
        reads(), health={STARTER.player_id: Health(Position.QB, 0.5, Absence.OUT)}
    )
    playing = Overrides(plays={(STARTER.player_id, WEEK): True})

    assert season_stages(doubted, playing).season.scores[(WEEK, 1)] == qb(20.0)


def test_a_pulled_week_counts_for_nothing_once_its_game_has_begun() -> None:
    """With no chance of playing left to weigh, ESPN's figure of nothing stands."""
    pulled = replace(
        reads(weekly=figures()), if_plays={(STARTER.player_id, WEEK): {SCORED: 20.0}}
    )
    rosters = tuple(
        replace(
            roster,
            entries=tuple(
                replace(entry, projection=None)
                if entry.player.player_id == STARTER.player_id
                else entry
                for entry in roster.entries
            ),
        )
        for roster in pulled.rosters
    )
    kicked_off = max(
        game.kickoff
        for (_, week), game in pulled.nfl.games.items()
        if week == WEEK and game.kickoff is not None
    )
    stages = standing(
        Health(Position.QB, 0.76, Absence.QUESTIONABLE),
        replace(pulled, rosters=rosters, now=kicked_off + timedelta(hours=1)),
    )
    (starter,) = (
        one
        for one in stages.players
        if one.week == WEEK and one.player.player_id == STARTER.player_id
    )
    assert starter.projection == 0.0


def test_a_starter_at_a_position_not_scored_refuses_the_season() -> None:
    held = reads()
    rosters = tuple(
        replace(
            roster,
            entries=tuple(
                replace(entry, player=replace(entry.player, default_position_id=9))
                if entry.player.player_id == STARTER.player_id
                else entry
                for entry in roster.entries
            ),
        )
        for roster in held.rosters
    )
    with pytest.raises(ValueError, match="no position the odds can score"):
        season_stages(
            replace(
                held,
                rosters=rosters,
                health={BACKUP.player_id: Health(Position.QB, 0.1)},
            )
        )


@pytest.mark.parametrize(("sits", "planned"), [(0.45, STARTER), (0.55, BACKUP)])
def test_a_team_plans_on_whoever_is_likely_to_play(
    sits: float, planned: Player
) -> None:
    """20 points against a backup's 12."""
    stages = standing(Health(Position.QB, sits, Absence.QUESTIONABLE))

    assert planned.player_id in started(stages, WEEK)


def test_a_player_likely_to_sit_keeps_a_seat_nobody_else_fills() -> None:
    doubted = replace(
        reads(),
        health={
            STARTER.player_id: Health(Position.QB, 0.9, Absence.DOUBTFUL),
            BACKUP.player_id: Health(Position.QB, 1.0, Absence.OUT),
        },
    )

    assert STARTER.player_id in started(season_stages(doubted), WEEK)


def started(stages: SeasonStages, week: int) -> set[int]:
    (lineup,) = (one for one in stages.lineups if (one.team_id, one.week) == (1, week))
    return {player.player.player_id for player in lineup.starters}


def starts(plan: GameSeason) -> list[int]:
    """Who team 1 starts this week if everybody plays."""
    one = next(m for m in plan.managers[WEEK] if m.team == 1)
    node = one.start
    started: list[int] = []
    for at in range(len(one.week.times)):
        chosen, seats = one.choose(at, node)
        started += chosen
        node = replace(node, seats=seats)
    return started


def test_game_plan_reuses_locks_set_starters_byes_and_scoring() -> None:
    from fantasy_state.game_season import game_plan

    rule = Rule(2.0)
    bench = BACKUP.player_id
    plan = game_plan(
        reads(),
        Overrides(
            lineups={(1, WEEK): None},
            scoring={SCORED: rule},
            plays={(STARTER.player_id, WEEK): False},
        ),
    )
    assert plan.rules[SCORED] == rule
    first = plan.weeks[0]
    assert [p.player_id for p in first.rosters[1]] == [bench]
    assert first.sits[STARTER.player_id] == 1
    assert DEFENCE_ON_BYE.player_id not in first.sits
    live = game_plan(
        reads(now=KICKOFF + timedelta(seconds=1)),
        Overrides(plays={(bench, WEEK): False}),
    )
    (locked,) = live.weeks[0].rosters[1]
    assert locked.player_id == bench and locked.locked and locked.sits == 1
    with pytest.raises(ValueError, match="point overrides"):
        game_plan(reads(), Overrides(projections={(bench, WEEK): 13}))


def test_a_drop_cannot_clear_an_nfl_absence_and_a_negative_seat_stays_empty() -> None:
    from fantasy_state.game_season import game_plan

    key = (STARTER.player_id, WEEK)
    out = Overrides(plays={key: False})
    kept = game_plan(reads(), out)
    dropped = game_plan(reads(), replace(out, rosters={key: None}))
    assert kept.weeks[0].sits == dropped.weeks[0].sits
    assert dropped.weeks[0].sits[STARTER.player_id] == 1
    negative = game_plan(reads(), Overrides(scoring={SCORED: Rule(-1)}))
    assert not starts(negative)


def test_game_plan_seats_the_lines_given_and_stops_where_asked() -> None:
    from fantasy_state.game_season import game_plan

    full = game_plan(reads())
    assert len(full.weeks) > 1
    only = game_plan(reads(), through=WEEK)
    assert only.weeks == full.weeks[:1]

    # The backup's line is now the better one, and a stranger's is passed over.
    lines = {
        (STARTER.player_id, WEEK): {SCORED: 1.0},
        (BACKUP.player_id, WEEK): {SCORED: 30.0},
        (999, WEEK): {SCORED: 50.0},
    }
    assert starts(game_plan(reads(), lines=lines, through=WEEK)) == [BACKUP.player_id]


def test_an_unrelated_projection_change_reuses_other_lineup_searches() -> None:
    from fantasy_state.season_model import _starters

    _starters.cache_clear()
    before = staged()
    misses = _starters.cache_info().misses
    after = staged(
        Overrides(projections={(STARTER.player_id, 4): 31.0}),
        now=RUN_AT + timedelta(seconds=1),
    )
    assert before.season.scores[(4, 1)] != after.season.scores[(4, 1)]
    assert _starters.cache_info().misses == misses + 1
    assert _starters.cache_info().hits > 0
