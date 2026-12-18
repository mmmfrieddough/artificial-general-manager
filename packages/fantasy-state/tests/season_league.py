"""A two-team league in week 3 of a four-week regular season and a one-round
playoff, written out as the records the season model is played out from."""

from collections.abc import Collection
from dataclasses import replace
from datetime import UTC, datetime

from espn_fantasy import (
    AcquisitionRules,
    League,
    LeagueSchedule,
    Matchup,
    MatchupSide,
    NflGame,
    NflSeasonSchedule,
    Player,
    ProTeam,
    Roster,
    RosterEntry,
    RosterStructure,
    ScoringRule,
    StandingsRules,
    StatHorizon,
    StatKind,
    StatLine,
    StatSurface,
    Team,
    TeamRecord,
    TieRule,
    TradeRules,
    WinLoss,
)
from fantasy_state import SeasonReads, season_weeks

SEASON = 2026
WEEK = 3
FINAL = 5
QB, DEFENCE, BENCH = 0, 16, 20
SCORED = 53
"""The one stat the league scores, at a point apiece, so a projected line's
count is its points."""
BUFFALO, MIAMI, DENVER = 2, 15, 7

RUN_AT = datetime(2026, 9, 24, 13, 30, tzinfo=UTC)
KICKOFF = datetime(2026, 9, 27, 17, 0, tzinfo=UTC)


def league() -> League:
    return League(
        league_id=99,
        name="Test League",
        season=SEASON,
        size=2,
        scoring_type="H2H_POINTS",
        current_scoring_period=WEEK,
        current_matchup_period=WEEK,
        first_scoring_period=1,
        final_scoring_period=17,
        playoff_team_count=2,
        is_active=True,
        scoring_rules=(
            ScoringRule(
                stat_id=SCORED, points=1.0, points_overrides={}, is_reverse=False
            ),
        ),
        roster=RosterStructure(
            lineup_slot_counts={QB: 1, DEFENCE: 1, BENCH: 2},
            lineup_slot_names={QB: "QB", DEFENCE: "D/ST", BENCH: "Bench"},
            position_limits={1: 4, 16: 3},
            lineup_lock="INDIVIDUAL_GAME",
            roster_lock="INDIVIDUAL_GAME",
            uses_undroppable_list=True,
        ),
        acquisition=AcquisitionRules(
            acquisition_type="WAIVERS",
            waiver_order_reset=False,
            waiver_hours=24,
            uses_acquisition_budget=False,
            acquisition_budget=0,
            minimum_bid=0,
            season_acquisition_limit=None,
            matchup_acquisition_limit=None,
            matchup_limit_per_scoring_period=False,
            locks_teams_not_eligible_for_place=None,
        ),
        trade=TradeRules(
            deadline=datetime(2026, 11, 25, 5, 0, tzinfo=UTC),
            max_trades=None,
            review_window_hours=24,
            veto_votes_required=2,
        ),
        standings=StandingsRules(
            seeding_tiebreaker="TOTAL_POINTS_SCORED",
            matchup_tie=TieRule(rule="NONE", compares=None),
            playoff_matchup_tie=TieRule(rule="NONE", compares=None),
            playoff_reseed=False,
            consolation_ladder=True,
        ),
    )


def teams() -> tuple[Team, ...]:
    return tuple(
        Team(
            team_id=index,
            name=f"Team {index}",
            abbrev=f"T{index}",
            owner_ids=(),
            owners=(),
            record=TeamRecord(
                wins=0,
                losses=0,
                ties=0,
                points_for=0.0,
                points_against=0.0,
                games_back=0.0,
                streak_type="NONE",
                streak_length=0,
            ),
            division_id=0,
            division_record=WinLoss(),
            playoff_seed=index,
            waiver_rank=index,
            acquisition_budget_spent=0,
            transaction_locked=False,
            playoff_outlook=None,
        )
        for index in (1, 2)
    )


def player(
    player_id: int,
    name: str,
    *,
    pro_team_id: int = BUFFALO,
    eligible_slots: tuple[int, ...] = (QB, BENCH),
    position_id: int = 1,
    injury_status: str = "ACTIVE",
) -> Player:
    return Player(
        player_id=player_id,
        name=name,
        default_position_id=position_id,
        eligible_slots=eligible_slots,
        pro_team_id=pro_team_id,
        injury_status=injury_status,
        injured=False,
        pool_status="ONTEAM",
        waiver_clears_at=None,
        on_team_id=1,
        lineup_locked=False,
        roster_locked=False,
        draft_ranks={},
        trade_locked=False,
        droppable=True,
        percent_owned=None,
        stats=(),
    )


STARTER = player(11, "Starting Quarterback")
BACKUP = player(12, "Backup Quarterback")
DEFENCE_ON_BYE = player(
    13,
    "Bye Defence",
    pro_team_id=DENVER,
    eligible_slots=(DEFENCE, BENCH),
    position_id=16,
)
OTHER = player(21, "Other Quarterback")
FREE = replace(player(31, "Free Quarterback"), pool_status="FREEAGENT", on_team_id=0)


def projection(week: int, points: float) -> StatLine:
    return StatLine(
        surface=StatSurface(
            kind=StatKind.PROJECTION,
            horizon=StatHorizon.WEEK,
            season=SEASON,
            scoring_period=week,
        ),
        points=points,
        average=None,
        component_count=1,
        game_id=None,
        pro_team_id=None,
        components={SCORED: points},
    )


def carrying(one: Player, points: float, *weeks: int) -> Player:
    """The player carrying the same projection for each of `weeks`."""
    return replace(one, stats=tuple(projection(week, points) for week in weeks))


def nfl() -> NflSeasonSchedule:
    """Buffalo plays Miami in week 3 and Denver is on its bye."""
    game = NflGame(
        game_id=401,
        scoring_period=WEEK,
        home_team_id=MIAMI,
        away_team_id=BUFFALO,
        kickoff=KICKOFF,
        valid_for_locking=True,
    )
    return NflSeasonSchedule(
        teams={
            BUFFALO: ProTeam(team_id=BUFFALO, abbrev="BUF", bye_week=9),
            MIAMI: ProTeam(team_id=MIAMI, abbrev="MIA", bye_week=9),
            DENVER: ProTeam(team_id=DENVER, abbrev="DEN", bye_week=WEEK),
        },
        games={(BUFFALO, WEEK): game, (MIAMI, WEEK): game},
    )


def side(team_id: int, points: float) -> MatchupSide:
    return MatchupSide(
        team_id=team_id,
        points=points,
        projected_points=None,
        pregame_projected_points=None,
        win_probability=None,
    )


def meeting(
    period: int, home: float = 0.0, away: float = 0.0, winner: str = "UNDECIDED"
) -> Matchup:
    return Matchup(
        matchup_id=period,
        matchup_period=period,
        home=side(1, home),
        away=side(2, away),
        winner=winner,
        playoff_tier="NONE",
    )


def schedule(*matchups: Matchup) -> LeagueSchedule:
    return LeagueSchedule(
        current_matchup_period=WEEK,
        regular_season_matchup_periods=4,
        scoring_periods={period: (period,) for period in range(1, FINAL + 1)},
        matchups=matchups or (meeting(3), meeting(4)),
        divisions={0: "League Standings"},
    )


def entry(slot: int, one: Player, points: float) -> RosterEntry:
    """A roster entry carrying his projection for the current week, as a roster
    read for that week attaches it."""
    return RosterEntry(
        lineup_slot_id=slot,
        status="NORMAL",
        injury_status=None,
        player=one,
        projection=projection(WEEK, points),
        result=None,
    )


def rosters(starter: Player = STARTER) -> tuple[Roster, ...]:
    """The defence on bye carries a projection, as ESPN can give one there."""
    return (
        Roster(
            team_id=1,
            entries=(
                entry(BENCH, starter, 20.0),
                entry(QB, BACKUP, 12.0),
                entry(DEFENCE, DEFENCE_ON_BYE, 7.0),
            ),
        ),
        Roster(team_id=2, entries=(entry(QB, OTHER, 15.0),)),
    )


def figures(
    on: LeagueSchedule | None = None, *, skipping: Collection[tuple[int, int]] = ()
) -> tuple[Player, ...]:
    """Each player's projection for every week after this one, but for the
    player-weeks in `skipping`."""
    later = season_weeks(on or schedule(), current_week=WEEK)
    return tuple(
        carrying(
            one,
            points,
            *(week for week in later if (one.player_id, week) not in skipping),
        )
        for one, points in (
            (STARTER, 20.0),
            (BACKUP, 12.0),
            (OTHER, 15.0),
            (FREE, 30.0),
        )
    )


def reads(
    *,
    on: LeagueSchedule | None = None,
    weekly: tuple[Player, ...] | None = None,
    held: tuple[Roster, ...] | None = None,
    unrostered: tuple[Player, ...] = (),
    now: datetime = RUN_AT,
) -> SeasonReads:
    return SeasonReads(
        league=league(),
        schedule=on or schedule(),
        teams=teams(),
        rosters=held or rosters(),
        figures=figures(on) if weekly is None else weekly,
        nfl=nfl(),
        now=now,
        unrostered=unrostered,
    )
