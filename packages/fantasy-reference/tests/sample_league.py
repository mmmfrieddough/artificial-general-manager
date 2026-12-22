"""One small league, written out as the canonical records a turn assembles."""

from collections.abc import Callable
from dataclasses import replace
from datetime import UTC, datetime
from typing import Any

from espn_fantasy import (
    FREE_AGENCY,
    AcquisitionRules,
    ActivityTopic,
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
    StandingsRules,
    StatHorizon,
    StatKind,
    StatLine,
    StatSurface,
    Team,
    TeamRecord,
    TieRule,
    TradeRules,
    Transaction,
    TransactionItem,
    WinLoss,
)
from espn_fantasy.activity import parse_activity
from fantasy_data import InactiveGame, InactivePlayer, InactiveState
from fantasy_reference import Inactives, Snapshot
from fantasy_state import AvailabilityAuthority, Installation, SourceAttribution

SEASON = 2026
SCORING_PERIOD = 3
QB, RB, WR, DEFENCE, BENCH = 0, 2, 4, 16, 20
BUFFALO, MIAMI, DENVER = 2, 15, 7

SLOT_NAMES = {QB: "QB", RB: "RB", WR: "WR", DEFENCE: "D/ST", BENCH: "Bench"}

RUN_AT = datetime(2026, 9, 24, 13, 30, tzinfo=UTC)
KICKOFF = datetime(2026, 9, 27, 17, 0, tzinfo=UTC)


def installation(team_id: int = 1) -> Installation:
    return Installation(season=SEASON, league_id=99, team_id=team_id)


def league(name: str = "Test League") -> League:
    return League(
        league_id=99,
        name=name,
        season=SEASON,
        size=2,
        scoring_type="H2H_POINTS",
        current_scoring_period=SCORING_PERIOD,
        current_matchup_period=3,
        first_scoring_period=1,
        final_scoring_period=17,
        playoff_team_count=2,
        is_active=True,
        scoring_rules=(),
        roster=RosterStructure(
            lineup_slot_counts={QB: 1, RB: 1, WR: 1, DEFENCE: 1, BENCH: 2},
            lineup_slot_names=SLOT_NAMES,
            position_limits={1: 4, 2: 8, 3: 8, 4: 3, 5: 1, 16: None},
            lineup_lock="INDIVIDUAL_GAME",
            roster_lock="INDIVIDUAL_GAME",
            uses_undroppable_list=True,
        ),
        acquisition=AcquisitionRules(
            acquisition_type="WAIVERS",
            waiver_order_reset=False,
            waiver_hours=24,
            uses_acquisition_budget=True,
            acquisition_budget=100,
            minimum_bid=1,
            season_acquisition_limit=None,
            matchup_acquisition_limit=4,
            matchup_limit_per_scoring_period=True,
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


def teams(*names: str) -> tuple[Team, ...]:
    return tuple(
        Team(
            team_id=index,
            name=name,
            abbrev=f"T{index}",
            owner_ids=(),
            owners=(),
            record=TeamRecord(
                wins=index,
                losses=0,
                ties=0,
                points_for=100.5,
                points_against=90.25,
                games_back=0.0,
                streak_type="WIN",
                streak_length=index,
            ),
            division_id=0,
            division_record=WinLoss(),
            playoff_seed=index,
            waiver_rank=index,
            acquisition_budget_spent=0,
            transaction_locked=False,
            playoff_outlook=None,
        )
        for index, name in enumerate(names, start=1)
    )


def player(
    player_id: int,
    name: str,
    *,
    pro_team_id: int = BUFFALO,
    eligible_slots: tuple[int, ...] = (QB, BENCH),
    injury_status: str | None = "ACTIVE",
    lineup_locked: bool = False,
) -> Player:
    return Player(
        player_id=player_id,
        name=name,
        default_position_id=1,
        eligible_slots=eligible_slots,
        pro_team_id=pro_team_id,
        injury_status=injury_status,
        pool_status="ONTEAM",
        waiver_clears_at=None,
        on_team_id=1,
        lineup_locked=lineup_locked,
        roster_locked=False,
        draft_ranks={},
        trade_locked=False,
        percent_owned=None,
        stats=(),
    )


def weekly_line(kind: StatKind, scoring_period: int, points: float | None) -> StatLine:
    return StatLine(
        surface=StatSurface(
            kind=kind,
            horizon=StatHorizon.WEEK,
            season=SEASON,
            scoring_period=scoring_period,
        ),
        points=points,
        average=None,
        component_count=0 if points is None else 4,
        game_id=None if kind is StatKind.PROJECTION else 401,
        pro_team_id=None,
    )


def with_figures(player: Player, *, projection: float | None = 18.75) -> Player:
    """The same player again, carrying his projection and latest results."""
    stats = (
        weekly_line(StatKind.PROJECTION, SCORING_PERIOD, projection),
        weekly_line(StatKind.ACTUAL, SCORING_PERIOD - 1, 21.0),
        # A week ESPN scored nothing in, which is not a week worth nothing.
        weekly_line(StatKind.ACTUAL, SCORING_PERIOD - 2, None),
    )
    return replace(player, stats=stats)


def rostering(turn: Snapshot, change: Callable[[Player], Player]) -> Snapshot:
    """The turn with every player it holds changed, on the roster and off it."""
    assert turn.roster is not None and turn.figures is not None
    figures = {player_id: change(one) for player_id, one in turn.figures.items()}
    entries = tuple(
        replace(entry, player=figures[entry.player.player_id])
        for entry in turn.roster.entries
    )
    return replace(turn, figures=figures, roster=replace(turn.roster, entries=entries))


def nfl() -> NflSeasonSchedule:
    game = NflGame(
        game_id=401,
        scoring_period=SCORING_PERIOD,
        home_team_id=MIAMI,
        away_team_id=BUFFALO,
        kickoff=KICKOFF,
        valid_for_locking=True,
    )
    return NflSeasonSchedule(
        teams={
            BUFFALO: ProTeam(team_id=BUFFALO, abbrev="BUF", bye_week=9),
            MIAMI: ProTeam(team_id=MIAMI, abbrev="MIA", bye_week=9),
            DENVER: ProTeam(team_id=DENVER, abbrev="DEN", bye_week=SCORING_PERIOD),
        },
        games={(BUFFALO, SCORING_PERIOD): game, (MIAMI, SCORING_PERIOD): game},
    )


def schedule() -> LeagueSchedule:
    def matchup(period: int, points: float) -> Matchup:
        return Matchup(
            matchup_id=period,
            matchup_period=period,
            home=MatchupSide(
                team_id=1,
                points=points,
                projected_points=110.5,
                pregame_projected_points=98.0,
                win_probability=0.75,
            ),
            away=MatchupSide(
                team_id=2,
                points=points + 1,
                projected_points=None,
                pregame_projected_points=None,
                win_probability=None,
            ),
            winner="UNDECIDED",
            playoff_tier="NONE",
        )

    return LeagueSchedule(
        current_matchup_period=3,
        regular_season_matchup_periods=14,
        scoring_periods={3: (3,), 4: (4,)},
        matchups=(matchup(3, 88.0), matchup(4, 0.0)),
        divisions={0: "League Standings"},
    )


def move(
    player_id: int, *, action: str = "ADD", sender: int = FREE_AGENCY, receiver: int = 1
) -> TransactionItem:
    return TransactionItem(
        player_id=player_id,
        action=action,
        from_team_id=sender,
        to_team_id=receiver,
        from_lineup_slot_id=-1,
        to_lineup_slot_id=BENCH,
    )


def filed(
    transaction_id: str,
    *items: TransactionItem,
    stage: str = "FREEAGENT",
    status: str | None = "EXECUTED",
    execution_type: str = "EXECUTE",
    team_id: int = 1,
    at: datetime = RUN_AT,
    processed_at: datetime | None = None,
    expires_at: datetime | None = None,
    bid_amount: int = 0,
    by_league_processor: bool = False,
    answers: str | None = None,
) -> Transaction:
    """One transaction as the history reports it."""
    return Transaction(
        transaction_id=transaction_id,
        team_id=team_id,
        member_id=None if by_league_processor else "{MEMBER}",
        stage=stage,
        status=status,
        execution_type=execution_type,
        scoring_period=SCORING_PERIOD,
        bid_amount=bid_amount,
        is_league_manager=False,
        proposed_at=at,
        expires_at=expires_at,
        accepted_at=None,
        processed_at=processed_at,
        related_transaction_id=answers,
        team_responses={},
        items=items,
    )


def pending(player_id: int) -> tuple[Transaction, ...]:
    return (
        Transaction(
            transaction_id="abc",
            team_id=1,
            member_id="{MEMBER}",
            stage="WAIVER",
            status="PENDING",
            execution_type="EXECUTE",
            scoring_period=SCORING_PERIOD,
            bid_amount=12,
            is_league_manager=False,
            proposed_at=datetime(2026, 9, 23, 4, 0, tzinfo=UTC),
            expires_at=None,
            accepted_at=None,
            processed_at=None,
            related_transaction_id=None,
            team_responses={},
            items=(
                TransactionItem(
                    player_id=player_id,
                    action="ADD",
                    from_team_id=-1,
                    to_team_id=1,
                    from_lineup_slot_id=-1,
                    to_lineup_slot_id=BENCH,
                ),
            ),
        ),
    )


def roster_entry(slot: int, one: Player) -> RosterEntry:
    return RosterEntry(
        lineup_slot_id=slot,
        status="NORMAL",
        injury_status=None,
        player=one,
        projection=None,
        result=None,
    )


def snapshot() -> Snapshot:
    """A turn where every dataset answered."""
    starter = player(11, "Starting Quarterback")
    benched = player(
        12,
        "Benched Receiver",
        pro_team_id=DENVER,
        eligible_slots=(WR, BENCH),
        injury_status="QUESTIONABLE",
    )
    # A defence carries a negative id and no injury status at all.
    defence = player(-13, "Bills D/ST", eligible_slots=(DEFENCE,), injury_status=None)
    spare = player(14, "Spare Runner", eligible_slots=(RB, BENCH))
    starter, benched, defence, spare = map(
        with_figures, (starter, benched, defence, spare)
    )
    return Snapshot(
        run_at=RUN_AT,
        installation=installation(),
        league=league(),
        teams=teams("Home Team", "Away Team"),
        nfl=nfl(),
        roster=Roster(
            team_id=1,
            entries=(
                roster_entry(BENCH, benched),
                roster_entry(QB, starter),
                roster_entry(DEFENCE, defence),
                roster_entry(BENCH, spare),
            ),
        ),
        figures={one.player_id: one for one in (starter, benched, defence, spare)},
        schedule=schedule(),
        pending=pending(12),
    )


def listed(club: str, *players: tuple[str, str]) -> tuple[InactivePlayer, ...]:
    source = SourceAttribution(
        provider="nfl.com",
        authority=AvailabilityAuthority.OFFICIAL_GAME_DAY,
        observed_at=RUN_AT,
    )
    return tuple(
        InactivePlayer(club=club, player_name=name, position=position, source=source)
        for position, name in players
    )


def inactives(*games: InactiveGame) -> Inactives:
    return Inactives(state=InactiveState.PUBLISHED, games=games)


def game_of(away: str, home: str, *listed_players: InactivePlayer) -> InactiveGame:
    return InactiveGame(
        season=SEASON,
        week=SCORING_PERIOD,
        away=away,
        home=home,
        listed=listed_players,
    )


def feed_topic(
    topic_id: str,
    message_type_id: int,
    *messages: dict[str, Any],
    at: datetime = RUN_AT,
    kind: str = "ACTIVITY_TRANSACTIONS",
    author: str = "{MEMBER}",
) -> ActivityTopic:
    """One activity feed topic, each message given as the keys it adds."""
    stamp = int(at.timestamp() * 1000)
    (topic,) = parse_activity(
        {
            "topics": [
                {
                    "id": topic_id,
                    "type": kind,
                    "date": stamp,
                    "messages": [
                        {
                            "id": f"{topic_id}-{index}",
                            "messageTypeId": message_type_id,
                            "date": stamp,
                            "author": author,
                        }
                        | message
                        for index, message in enumerate(messages)
                    ],
                }
            ]
        }
    )
    return topic
