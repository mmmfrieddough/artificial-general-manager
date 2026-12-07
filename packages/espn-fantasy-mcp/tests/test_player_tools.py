"""Player figures the agent would act on as facts they are not: a week nobody
played reported as a scoreless one, one figure read for another, a filter that
silently matched everyone or nobody, a list ordered or paged so that the player
wanted falls out of it, and a cached projection read as the one ESPN holds now.
"""

import json
from collections.abc import Callable, Sequence
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

import anyio
import httpx
import pytest
from espn_fantasy.transport import CACHE_SOURCE, EspnHttpClient, TransportPolicy
from espn_fantasy_mcp import build_server
from fantasy_state import (
    ProjectionSnapshot,
    SnapshotPlayer,
    SqliteReadCache,
    connect,
    open_snapshots,
    read_credentials,
)
from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import CallToolResult
from synthetic import (
    BEFORE_KICKOFF,
    CHICAGO,
    DETROIT,
    GAME_WEEK,
    KANSAS_CITY,
    KICKOFF,
    MEMBERS,
    NFL_BODY,
    NFL_GAME,
    SEASON,
    SWID,
    install,
    league_body,
)

type MockHandler = Callable[[httpx.Request], httpx.Response]
type Entries = Callable[[httpx.Request], list[dict[str, Any]]]

CURRENT_WEEK = GAME_WEEK
HOLDING_TEAM = 1
RIVAL_TEAM = 2
QUARTERBACK_SLOT = 0
RUNNING_BACK_SLOT = 2
FLEX_SLOT = 23
RUNNING_BACK = 2
RECEIVER = 3
DEFENCE = 16
GIBBS = 4429795
DETROIT_DEFENCE = -16008

LEAGUE_BODY = league_body(
    scoring_period=CURRENT_WEEK,
    current_matchup=CURRENT_WEEK,
    first_period=1,
    final_period=17,
    lineup_slot_counts={"0": 1, "2": 2, "23": 1, "20": 6},
)


def team(team_id: int, name: str) -> dict[str, Any]:
    return {
        "id": team_id,
        "abbrev": name[:3].upper(),
        "name": name,
        "owners": [SWID],
        "playoffSeed": team_id,
        "divisionId": 0,
        "waiverRank": team_id,
        "isTransactionLocked": False,
        "transactionCounter": {"acquisitionBudgetSpent": 0},
        "record": {
            "division": {"wins": 0, "losses": 0, "ties": 0},
            "overall": {
                "wins": 1,
                "losses": 1,
                "ties": 0,
                "pointsFor": 1.0,
                "pointsAgainst": 1.0,
            },
        },
    }


TEAMS_BODY: dict[str, Any] = {
    "teams": [team(HOLDING_TEAM, "The Holding Team"), team(RIVAL_TEAM, "The Rivals")],
    "members": MEMBERS,
}

WAIVER_RUN_MS = 1790751600000
"""Wednesday September 30, 2026 at 03:00 Eastern, as ESPN sends it."""


def week_projection(scoring_period: int, points: float) -> dict[str, Any]:
    return {
        "id": f"11{SEASON}{scoring_period}",
        "statSourceId": 1,
        "statSplitTypeId": 1,
        "externalId": f"{SEASON}{scoring_period}",
        "scoringPeriodId": scoring_period,
        "seasonId": SEASON,
        "appliedTotal": points,
        "appliedAverage": None,
        "stats": {"24": 14.2},
    }


def unprojected_week(scoring_period: int) -> dict[str, Any]:
    """What ESPN sends for a week it projects nothing in: a zero total over no
    components."""
    return {**week_projection(scoring_period, 0.0), "stats": {}}


def season_projection(points: float) -> dict[str, Any]:
    return {
        "id": f"10{SEASON}",
        "statSourceId": 1,
        "statSplitTypeId": 0,
        "seasonId": SEASON,
        "appliedTotal": points,
        "appliedAverage": None,
        "stats": {"24": 240.0},
    }


SEASON_RESULT = {
    "id": f"00{SEASON}",
    "statSourceId": 0,
    "statSplitTypeId": 0,
    "seasonId": SEASON,
    "appliedTotal": 88.4,
    "appliedAverage": 17.68,
    "stats": {"24": 60.0},
}


def weekly_result(
    scoring_period: int,
    points: float,
    *,
    season: int = SEASON,
    stats: dict[str, float] | None = None,
) -> dict[str, Any]:
    game = f"40187{season}{scoring_period:02}"
    return {
        "id": f"01{game}",
        "statSourceId": 0,
        "statSplitTypeId": 1,
        "externalId": game,
        "scoringPeriodId": scoring_period,
        "seasonId": season,
        "appliedTotal": points,
        "appliedAverage": None,
        "stats": {"24": points} if stats is None else stats,
    }


def entry(
    player_id: int = GIBBS,
    name: str = "Jahmyr Gibbs",
    *stats: dict[str, Any],
    status: str = "FREEAGENT",
    on_team: int = 0,
    position: int = RUNNING_BACK,
    slots: Sequence[int] = (2, 3, 23, 7, 20, 21),
    pro_team: int = DETROIT,
    owned: float | None = None,
) -> dict[str, Any]:
    """One `kona_player_info` pool entry, carrying what `parse_player` reads."""
    return {
        "id": player_id,
        "status": status,
        "onTeamId": on_team,
        "lineupLocked": False,
        "rosterLocked": False,
        "tradeLocked": True,
        **({"waiverProcessDate": WAIVER_RUN_MS} if status == "WAIVERS" else {}),
        "player": {
            "id": player_id,
            "fullName": name,
            "defaultPositionId": position,
            "eligibleSlots": list(slots),
            "proTeamId": pro_team,
            "injuryStatus": "ACTIVE",
            "injured": False,
            **({} if owned is None else {"ownership": {"percentOwned": owned}}),
            "stats": list(stats),
        },
    }


def rostered(
    player_id: int, name: str, *stats: dict[str, Any], on_team: int = HOLDING_TEAM
) -> dict[str, Any]:
    return entry(player_id, name, *stats, status="ONTEAM", on_team=on_team)


def answering(entries: Entries) -> MockHandler:
    """Answer whichever reads a player tool makes, the players from `entries`.

    ESPN applies the pool and slot filters itself. This answers every read
    with every entry, so what reaches a result is what the tool kept.
    """

    def handler(request: httpx.Request) -> httpx.Response:
        view = request.url.params["view"]
        if view == "mSettings":
            return httpx.Response(200, json=LEAGUE_BODY)
        if view == "mTeam":
            return httpx.Response(200, json=TEAMS_BODY)
        if view == "proTeamSchedules_wl":
            return httpx.Response(200, json=NFL_BODY)
        return httpx.Response(200, json={"players": entries(request)})

    return handler


def serving(*entries: dict[str, Any]) -> MockHandler:
    return answering(lambda _: list(entries))


def recorded(handler: MockHandler) -> tuple[list[httpx.Request], MockHandler]:
    """The same handler, with every request it answered kept."""
    asked: list[httpx.Request] = []

    def record(request: httpx.Request) -> httpx.Response:
        asked.append(request)
        return handler(request)

    return asked, record


def player_filter(request: httpx.Request) -> dict[str, Any]:
    """The player selection a request carried."""
    sent: dict[str, Any] = json.loads(request.headers["X-Fantasy-Filter"])["players"]
    return sent


def freshness_read(request: httpx.Request) -> bool:
    return request.url.path.endswith("/leaguedefaults/3")


def season_read(request: httpx.Request) -> bool:
    """One week's whole pool, which the rest of the season is read against,
    told apart by selecting nobody in particular."""
    return not freshness_read(request) and not {"filterStatus", "filterIds"} & set(
        player_filter(request)
    )


def season_requests(asked: list[httpx.Request]) -> list[httpx.Request]:
    return [
        one
        for one in asked
        if one.url.params["view"] == "kona_player_info" and season_read(one)
    ]


def player_requests(asked: list[httpx.Request]) -> list[httpx.Request]:
    """The reads a tool made for the players it answers about."""
    return [
        one
        for one in asked
        if one.url.params["view"] == "kona_player_info" and not season_read(one)
    ]


def pool_request(asked: list[httpx.Request]) -> dict[str, Any]:
    """The one request that asked for players, and the filter it carried."""
    (request,) = player_requests(asked)
    return player_filter(request)


@pytest.fixture
def configured(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    install(tmp_path, monkeypatch)


def server(
    handler: MockHandler,
    cache: SqliteReadCache | None = None,
    now: datetime = BEFORE_KICKOFF,
) -> MCPServer:
    def connect_espn() -> EspnHttpClient:
        return EspnHttpClient(
            credentials=read_credentials,
            # Room for a read per projected week without waiting on the budget.
            policy=TransportPolicy(max_attempts=1, burst_requests=40),
            cache=cache,
            transport=httpx.MockTransport(handler),
            telemetry=lambda record: None,
        )

    return build_server(connect_espn, clock=lambda: now)


def call(
    handler: MockHandler,
    tool: str,
    arguments: dict[str, Any] | None = None,
    cache: SqliteReadCache | None = None,
) -> Any:
    result = anyio.run(server(handler, cache).call_tool, tool, arguments or {})
    assert isinstance(result, CallToolResult)
    assert not result.is_error, result.content
    return result.structured_content


def refusal(handler: MockHandler, tool: str, arguments: dict[str, Any]) -> str:
    with pytest.raises(ToolError) as refused:
        anyio.run(server(handler).call_tool, tool, arguments)
    return str(refused.value)


def find(handler: MockHandler, **arguments: Any) -> Any:
    return call(handler, "espn_find_players", arguments)


def only_group(read: dict[str, Any]) -> dict[str, Any]:
    (group,) = read["groups"]
    assert isinstance(group, dict)
    return group


def ids(group: dict[str, Any]) -> list[int]:
    return [player["player_id"] for player in group["players"]]


def card(handler: MockHandler) -> Any:
    return call(handler, "espn_get_player", {"player_id": GIBBS})


def by_week(read: dict[str, Any], figure: str) -> dict[int, Any]:
    return {week["scoring_period"]: week[figure] for week in read["weeks"]}


@pytest.mark.usefixtures("configured")
def test_the_list_asks_for_both_pools_nobody_holds_by_default() -> None:
    # A free agent is added outright and a player on waivers is claimed, so a
    # read that took only one of the two hides half of what can be had.
    asked, record = recorded(serving(entry(status="WAIVERS")))

    read = find(record)

    assert pool_request(asked)["filterStatus"] == {"value": ["FREEAGENT", "WAIVERS"]}
    (player,) = only_group(read)["players"]
    assert (player["status"], player["fantasy_team"]) == ("waivers", None)
    # The run a claim processes at is what every waiver check is timed from.
    assert player["waiver_clears_at"] == "2026-09-30T07:00:00Z"


@pytest.mark.usefixtures("configured")
def test_the_list_reads_the_whole_pool_so_its_order_and_count_are_its_own() -> None:
    # ESPN sorts a bounded read by ownership alone and publishes no count of
    # what matched, so a bound here would page the market's order rather than
    # the one asked for and leave `matched` a guess.
    asked, record = recorded(serving(entry()))

    find(record)

    sent = pool_request(asked)
    assert "limit" not in sent
    assert "sortPercOwned" not in sent
    # No row carries a past result, and a window of none is refused.
    assert sent["filterStatsForTopScoringPeriodIds"]["value"] == 1


@pytest.mark.usefixtures("configured")
def test_the_week_projected_is_the_one_the_league_is_on_unless_named() -> None:
    # Nothing else tells the agent which week it is, and a projection for
    # another one answers the question it asked without saying so.
    stats = (week_projection(CURRENT_WEEK, 21.5), week_projection(7, 12.25))
    asked, record = recorded(serving(entry(GIBBS, "Jahmyr Gibbs", *stats)))

    current = find(record)
    ahead = find(record, week=7)

    assert [one.url.params["scoringPeriodId"] for one in player_requests(asked)] == [
        str(CURRENT_WEEK),
        "7",
    ]
    assert [read["week"] for read in (current, ahead)] == [CURRENT_WEEK, 7]
    assert [
        only_group(read)["players"][0]["projected_points"] for read in (current, ahead)
    ] == [21.5, 12.25]


@pytest.mark.usefixtures("configured")
def test_a_row_names_the_player_and_his_game_from_the_home_side() -> None:
    # The same game reaches the away side through the roster tools, and a
    # reader keyed off a fixed side names one of the two clubs as its own
    # opponent without anything looking wrong.
    read = find(serving(entry(owned=99.94)))

    (player,) = only_group(read)["players"]
    assert (player["name"], player["position"], player["pro_team"]) == (
        "Jahmyr Gibbs",
        "RB",
        "DET",
    )
    assert (player["game"]["kind"], player["game"]["opponent"]) == ("scheduled", "KC")
    assert player["game"]["is_home"] is True
    assert player["percent_owned"] == 99.94


@pytest.mark.usefixtures("configured")
def test_a_bye_is_told_apart_from_a_week_espn_published_no_game_for() -> None:
    # Both leave the player with no game and no projection worth acting on,
    # and only one of them is a fact about the player rather than about ESPN.
    handler = serving(entry(1, "Bear", pro_team=CHICAGO), entry(2, "Lion"))

    in_bye = {row["name"]: row["game"] for row in only_group(find(handler))["players"]}
    unpublished = only_group(find(handler, week=4))["players"]

    assert in_bye["Bear"] == {
        "kind": "bye",
        "opponent": None,
        "is_home": None,
        "kickoff": None,
    }
    assert in_bye["Lion"]["kind"] == "scheduled"
    assert [row["game"]["kind"] for row in unpublished] == ["not_published"] * 2


@pytest.mark.usefixtures("configured")
def test_a_position_asks_espn_for_everyone_eligible_at_any_slot_named() -> None:
    asked, record = recorded(serving(entry()))

    find(record, positions=["RB", "FLEX"])

    assert pool_request(asked)["filterSlotIds"] == {
        "value": [RUNNING_BACK_SLOT, FLEX_SLOT]
    }


@pytest.mark.usefixtures("configured")
def test_a_slot_this_league_does_not_start_is_refused_rather_than_ignored() -> None:
    # ESPN drops a filter key it does not recognize instead of refusing it, so
    # a slot that reached the wire unchecked would read as a pool with no
    # filter at all: every position, presented as the one that was asked for.
    asked, record = recorded(serving(entry()))

    refused = refusal(record, "espn_find_players", {"positions": ["Bench"]})

    assert "Bench" in refused
    assert "FLEX" in refused
    assert player_requests(asked) == []


@pytest.mark.usefixtures("configured")
def test_each_position_named_is_its_own_group_limited_on_its_own() -> None:
    # One limit shared by every position named is spent on the deepest one
    # and leaves the others out.
    handler = serving(
        entry(1, "Back One", week_projection(CURRENT_WEEK, 20.0), slots=(2, 23)),
        entry(2, "Back Two", week_projection(CURRENT_WEEK, 15.0), slots=(2, 23)),
        entry(
            3,
            "Receiver",
            week_projection(CURRENT_WEEK, 18.0),
            position=RECEIVER,
            slots=(4, 23),
        ),
        entry(
            4,
            "Passer",
            week_projection(CURRENT_WEEK, 30.0),
            slots=(QUARTERBACK_SLOT, 20),
        ),
    )

    read = find(handler, positions=["FLEX", "RB"], limit=2, sort="week")

    flex, backs = read["groups"]
    assert (flex["position"], ids(flex), flex["matched"]) == ("FLEX", [1, 3], 3)
    assert (backs["position"], ids(backs), backs["matched"]) == ("RB", [1, 2], 2)
    assert (flex["more_available"], backs["more_available"]) == (True, False)


@pytest.mark.usefixtures("configured")
def test_no_positions_is_one_group_over_everyone() -> None:
    handler = serving(entry(1, "Back", slots=(2, 23)), entry(2, "Passer", slots=(0,)))

    group = only_group(find(handler))

    assert (group["position"], sorted(ids(group))) == (None, [1, 2])


@pytest.mark.usefixtures("configured")
def test_more_rows_than_one_reply_carries_are_refused_rather_than_cut() -> None:
    # The runtime cuts an oversized reply from the middle without saying so,
    # which loses players silently where a refusal costs one more call.
    refused = refusal(
        serving(entry()),
        "espn_find_players",
        {"positions": ["RB", "FLEX"], "limit": 31},
    )

    assert "60" in refused


SORTED_POOL = (
    entry(10, "Even", week_projection(5, 5.0), owned=50.0),
    entry(11, "Unowned", week_projection(5, 20.0)),
    entry(12, "Tied", unprojected_week(5), owned=99.0),
    entry(13, "Lower", week_projection(5, -1.5), owned=50.0),
)


@pytest.mark.parametrize(
    ("sort", "order"),
    [
        ("above_line", [11, 10, 13, 12]),
        ("line_gap", [11, 10, 13, 12]),
        ("owned", [12, 10, 13, 11]),
    ],
)
@pytest.mark.usefixtures("configured")
def test_each_sort_puts_the_highest_first_and_a_player_with_no_figure_last(
    sort: str, order: list[int]
) -> None:
    # A missing figure sorted as zero lands above every negative one, and
    # equals left in arrival order page differently from one call to the next.
    read = find(serving(*SORTED_POOL), sort=sort)

    assert read["sort"] == sort
    assert ids(only_group(read)) == order


@pytest.mark.usefixtures("configured")
def test_the_week_sort_counts_a_missing_projection_as_zero() -> None:
    read = find(serving(*SORTED_POOL), sort="week")

    assert ids(only_group(read)) == [11, 10, 12, 13]


TWO_TEAM_LEAGUE = league_body(
    scoring_period=CURRENT_WEEK,
    current_matchup=CURRENT_WEEK,
    first_period=1,
    final_period=17,
    lineup_slot_counts={"2": 1, "20": 6},
    size=2,
)
"""Two teams starting a back each, so the line is the second best back."""

REST_OF_SEASON = range(CURRENT_WEEK, 18)
DETROIT_BYE = 8


def weekly(points: dict[int, float]) -> list[dict[str, Any]]:
    return [week_projection(week, value) for week, value in points.items()]


def two_team_pool(request: httpx.Request) -> httpx.Response:
    if request.url.params["view"] == "mSettings":
        return httpx.Response(200, json=TWO_TEAM_LEAGUE)
    playing = [week for week in REST_OF_SEASON if week != DETROIT_BYE]
    return serving(
        entry(1, "Starter", *weekly(dict.fromkeys(playing, 14.0))),
        entry(2, "Injured", *weekly({week: 18.0 for week in range(10, 18)})),
        # Projected in Detroit's bye as well, so only the schedule can rule
        # that week out.
        entry(3, "Backup", *weekly(dict.fromkeys(REST_OF_SEASON, 13.0))),
        entry(0, "Deep", *weekly(dict.fromkeys(playing, 8.0))),
    )(request)


def rest_of_season(read: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {row["name"]: row["rest_of_season"] for row in only_group(read)["players"]}


@pytest.mark.usefixtures("configured")
def test_a_starter_out_for_weeks_outranks_one_a_point_short_of_the_line() -> None:
    # The weeks he misses add nothing rather than counting against him, and
    # players who never reach the line come in order of how near they are.
    asked, record = recorded(two_team_pool)

    read = find(record)

    assert ids(only_group(read)) == [2, 1, 3, 0]
    figures = rest_of_season(read)
    # The line is 13 until he is back and 14 after.
    assert figures["Injured"] == {
        "per_game": 18.0,
        "games": 8,
        "line_gap": 4.0,
        "points_above_line": 32.0,
        "expected_points_above_line": pytest.approx(32.0 * 0.8012, abs=1e-3),
    }
    assert (figures["Starter"]["games"], figures["Starter"]["points_above_line"]) == (
        12,
        4.0,
    )
    assert (figures["Backup"]["games"], figures["Backup"]["points_above_line"]) == (
        12,
        0.0,
    )
    # One read per week the league still plays, and none after its last.
    assert sorted(
        int(one.url.params["scoringPeriodId"]) for one in season_requests(asked)
    ) == list(REST_OF_SEASON)


@pytest.mark.usefixtures("configured")
def test_a_game_already_kicked_off_is_not_one_still_to_play() -> None:
    result = anyio.run(
        server(two_team_pool, now=KICKOFF + timedelta(minutes=5)).call_tool,
        "espn_find_players",
        {},
    )

    assert isinstance(result, CallToolResult)
    assert result.structured_content is not None
    assert rest_of_season(result.structured_content)["Starter"]["games"] == 11


@pytest.mark.usefixtures("configured")
def test_pages_follow_one_another_and_say_when_the_list_has_ended() -> None:
    handler = serving(*(entry(number, f"Player {number}") for number in range(5)))

    pages = [
        only_group(find(handler, limit=2, offset=offset)) for offset in (0, 2, 4, 6)
    ]

    assert [ids(page) for page in pages] == [[0, 1], [2, 3], [4], []]
    assert [page["matched"] for page in pages] == [5, 5, 5, 5]
    assert [page["more_available"] for page in pages] == [True, True, False, False]


NAMED_POOL = (
    entry(1, "Eddy Piñeiro"),
    entry(2, "A.J. Brown"),
    entry(3, "Amon-Ra St. Brown"),
    rostered(4, "Jahmyr Gibbs"),
)


@pytest.mark.parametrize(
    ("query", "found"),
    [
        ("pineiro", [1]),
        ("PIÑEIRO", [1]),
        ("aj brown", [2]),
        ("brown", [2, 3]),
        ("amon-ra", [3]),
        ("st brown amon", [3]),
        ("gibbs", [4]),
        ("eddy brown", []),
    ],
)
@pytest.mark.usefixtures("configured")
def test_a_name_is_found_whatever_its_accents_case_and_punctuation(
    query: str, found: list[int]
) -> None:
    read = find(serving(*NAMED_POOL), name=query)

    assert sorted(ids(only_group(read))) == found


@pytest.mark.usefixtures("configured")
def test_a_name_search_looks_at_everyone_unless_a_pool_is_named() -> None:
    # A name the agent holds is as often a rostered player's as not, so
    # searching the available pool alone would report him as unknown.
    asked, record = recorded(serving(*NAMED_POOL))

    find(record, name="gibbs")
    find(record, name="gibbs", pool="available")

    everyone, available = (player_filter(one) for one in player_requests(asked))
    assert everyone["filterStatus"] == {"value": ["FREEAGENT", "WAIVERS", "ONTEAM"]}
    assert available["filterStatus"] == {"value": ["FREEAGENT", "WAIVERS"]}


@pytest.mark.usefixtures("configured")
def test_a_team_keeps_only_its_own_players_and_says_whose_they_are() -> None:
    asked, record = recorded(
        serving(
            rostered(1, "Ours"),
            rostered(2, "Theirs", on_team=RIVAL_TEAM),
            entry(3, "Nobody's"),
        )
    )

    read = find(record, team_id=RIVAL_TEAM)

    (player,) = only_group(read)["players"]
    assert (player["player_id"], player["status"], player["fantasy_team"]) == (
        2,
        "rostered",
        "The Rivals",
    )
    # A team's players are rostered ones, which the default pool holds none of.
    assert "ONTEAM" in pool_request(asked)["filterStatus"]["value"]


@pytest.mark.usefixtures("configured")
def test_a_team_the_league_does_not_have_is_refused() -> None:
    refused = refusal(serving(entry()), "espn_find_players", {"team_id": 99})

    assert "99" in refused


CARD_STATS = (
    week_projection(CURRENT_WEEK, 21.56760796),
    season_projection(365.66727684),
    SEASON_RESULT,
    # ESPN sends a total of zero for both of these, and only the component
    # count separates them.
    weekly_result(2, 0.0, stats={}),
    weekly_result(3, 0.0, stats={"58": 1.0, "156": 1.0, "210": 1.0}),
    weekly_result(4, 11.1),
    weekly_result(CURRENT_WEEK, 35.3),
    # Last season's, which the window reaches back into after a bye.
    weekly_result(17, 30.0, season=SEASON - 1),
)


@pytest.mark.usefixtures("configured")
def test_the_card_scores_each_week_of_the_season_and_none_it_has_not_played() -> None:
    # A week nobody played flattened to zero is acted on as a scoreless game
    # the player was fit for, and last season's week read as this season's
    # reports a game not yet played.
    read = card(serving(rostered(GIBBS, "Jahmyr Gibbs", *CARD_STATS)))

    points = by_week(read, "points")
    assert list(points) == list(range(1, 18))
    assert {week: points[week] for week in (1, 2, 3, 4, CURRENT_WEEK, 6, 17)} == {
        1: None,
        2: None,
        3: 0.0,
        4: 11.1,
        CURRENT_WEEK: 35.3,
        6: None,
        17: None,
    }
    games = by_week(read, "game")
    assert games[CURRENT_WEEK]["opponent"] == "KC"
    # Detroit's bye, and a week ESPN lists no game for.
    assert (games[8]["kind"], games[4]["kind"]) == ("bye", "not_published")


@pytest.mark.usefixtures("configured")
def test_the_card_keeps_the_season_and_week_figures_apart() -> None:
    # ESPN separates them by two numeric fields nobody reading the row can see,
    # and a rest-of-season figure read as a week is what a lineup is set on.
    read = card(serving(rostered(GIBBS, "Jahmyr Gibbs", *CARD_STATS)))

    assert read["current_scoring_period"] == CURRENT_WEEK
    assert read["projected_points"] == 21.56760796
    assert read["current_period_points"] == 35.3
    assert read["rest_of_season"]["per_game"] == 21.56760796
    assert read["season_points"] == 88.4


@pytest.mark.usefixtures("configured")
def test_the_card_names_the_player_and_says_who_holds_him() -> None:
    read = card(serving(rostered(GIBBS, "Jahmyr Gibbs")))

    assert (read["name"], read["position"], read["pro_team"]) == (
        "Jahmyr Gibbs",
        "RB",
        "DET",
    )
    assert (read["status"], read["fantasy_team"]) == ("rostered", "The Holding Team")
    # Slots 3, 7, 20 and 21 are ones this league does not start.
    assert read["eligible"] == ["RB", "FLEX"]
    assert read["locks"] == ["trade"]
    # Detroit's bye rather than the first one the season document lists.
    assert read["bye_week"] == 8


@pytest.mark.usefixtures("configured")
def test_the_card_asks_for_exactly_one_player_and_every_game_so_far() -> None:
    asked, record = recorded(serving(rostered(GIBBS, "Jahmyr Gibbs")))

    card(record)

    (request,) = player_requests(asked)
    sent = player_filter(request)
    assert sent["filterIds"] == {"value": [GIBBS]}
    assert "limit" not in sent
    assert request.url.params["scoringPeriodId"] == str(CURRENT_WEEK)
    assert sent["filterStatsForTopScoringPeriodIds"]["value"] == CURRENT_WEEK


@pytest.mark.usefixtures("configured")
def test_an_id_espn_does_not_know_is_refused_by_name() -> None:
    # ESPN answers an unknown id with no row rather than a failure, and a card
    # of nothing reads as a player with no figures.
    refused = refusal(serving(), "espn_get_player", {"player_id": 4036378})

    assert "4036378" in refused


def projections_by_week(request: httpx.Request) -> list[dict[str, Any]]:
    week = int(request.url.params["scoringPeriodId"])
    # Week 8 is Detroit's bye, in which ESPN projects a player nothing and a
    # defence something; week 6 is one ESPN expects him to miss.
    unprojected = week in {6, 8}
    back = unprojected_week(week) if unprojected else week_projection(week, 10.0 + week)
    return [
        entry(GIBBS, "Jahmyr Gibbs", back),
        entry(
            DETROIT_DEFENCE,
            "Lions D/ST",
            week_projection(week, 7.42),
            position=DEFENCE,
            slots=(16, 20),
        ),
    ]


@pytest.mark.usefixtures("configured")
def test_projections_read_only_the_weeks_the_pool_does_not_hold() -> None:
    # ESPN answers one week per read, and the pool already holds every week
    # after the current one, so reading them again doubles a look ahead.
    asked, record = recorded(answering(projections_by_week))

    read = call(
        record,
        "espn_get_projections",
        {"player_ids": [GIBBS, DETROIT_DEFENCE], "weeks": [8, CURRENT_WEEK, 6, 8, 3]},
    )

    requests = player_requests(asked)
    assert sorted(int(one.url.params["scoringPeriodId"]) for one in requests) == [
        3,
        CURRENT_WEEK,
    ]
    assert all(
        player_filter(one)["filterIds"] == {"value": [GIBBS, DETROIT_DEFENCE]}
        for one in requests
    )
    back, defence = read["result"]
    assert (back["name"], back["position"], back["pro_team"]) == (
        "Jahmyr Gibbs",
        "RB",
        "DET",
    )
    assert back["projections"] == {
        "3": 13.0,
        str(CURRENT_WEEK): 15.0,
        "6": None,
        "8": "bye",
    }
    # Weeks 5 to 17 bar the one he misses and Detroit's bye.
    assert back["rest_of_season"]["games"] == 11
    assert defence["position"] == "D/ST"
    assert defence["projections"]["8"] == "bye"
    # The figure a defence carries in its bye is no game.
    assert defence["rest_of_season"]["games"] == 12


@pytest.mark.usefixtures("configured")
def test_weeks_past_the_leagues_last_are_refused_before_espn_is_asked() -> None:
    # The league scores nothing after its final period, so a projection for a
    # later week only misleads about what a player is worth to it.
    asked, record = recorded(answering(projections_by_week))

    refused = refusal(
        record, "espn_get_projections", {"player_ids": [GIBBS], "weeks": [17, 18]}
    )
    listed = refusal(record, "espn_find_players", {"week": 18})

    assert "no week 18" in refused
    assert "no week 18" in listed
    assert player_requests(asked) == []


@pytest.mark.usefixtures("configured")
def test_projections_for_an_id_espn_does_not_know_are_refused_by_name() -> None:
    refused = refusal(
        answering(projections_by_week),
        "espn_get_projections",
        {"player_ids": [GIBBS, 4036378], "weeks": [CURRENT_WEEK]},
    )

    assert "4036378" in refused


class Clock:
    """The cache's clock, which the test moves rather than waits on."""

    def __init__(self) -> None:
        self.now = 0.0

    def __call__(self) -> float:
        return self.now


@pytest.mark.usefixtures("configured")
def test_a_figure_served_from_the_cache_says_how_old_it_is(tmp_path: Path) -> None:
    # A projection moves, and one taken from the shared file reads exactly like
    # one ESPN stands behind now unless the read says otherwise.
    clock = Clock()
    cache = SqliteReadCache(
        connect(tmp_path / "state.sqlite3"), source=CACHE_SOURCE, now=clock
    )
    asked, record = recorded(serving(entry()))

    try:
        fresh = call(record, "espn_find_players", cache=cache)
        clock.now = 30.0
        later = call(record, "espn_find_players", cache=cache)
    finally:
        cache.close()

    assert fresh["age_seconds"] == 0.0
    assert later["age_seconds"] == 30.0
    # The second turn is a separate child sharing the file, so every read it
    # made was answered from what the first one stored: the league, the NFL
    # season, the pool, and each week of the pool still to come.
    assert len(asked) == 3 + len(range(CURRENT_WEEK, 18))


AFTER_THE_GAME = KICKOFF + timedelta(hours=5)

PROJECTED_TARGETS = [9.0, 7.0, 5.5, 4.0]
SEEN_TARGETS = [5.0, 10.0, 2.0, 7.0]
PROJECTED_CARRIES = [14.0, 6.0, 2.0, 1.0]
SEEN_CARRIES = [9.0, 11.0, 1.0, 3.0]
UNRELATED = [0.2, -0.1, -0.3, 0.1]
"""Small moves that track neither the projection nor the result."""


def usage(stat: dict[str, Any], targets: float, carries: float) -> dict[str, Any]:
    return {**stat, "stats": {"58": targets, "23": carries}}


def week_players(*, absorbed: bool) -> list[dict[str, Any]]:
    """Four players a side of the week's one game, their coming weeks leaning
    toward what they saw where ESPN has absorbed it."""
    players = []
    for team in (DETROIT, KANSAS_CITY):
        for i, (pt, st, pc, sc, noise) in enumerate(
            zip(
                PROJECTED_TARGETS,
                SEEN_TARGETS,
                PROJECTED_CARRIES,
                SEEN_CARRIES,
                UNRELATED,
                strict=True,
            )
        ):
            nt, nc = (
                ((pt + st) / 2, (pc + sc) / 2) if absorbed else (pt + noise, pc - noise)
            )
            players.append(
                entry(
                    team * 100 + i,
                    f"Player {team}-{i}",
                    usage(week_projection(CURRENT_WEEK, 10.0), pt, pc),
                    usage(weekly_result(CURRENT_WEEK, 10.0), st, sc),
                    usage(week_projection(6, 10.0), nt, nc),
                    usage(week_projection(7, 10.0), nt, nc),
                    pro_team=team,
                )
            )
    return players


def freshness_after_the_game(
    handler: MockHandler, weeks: Sequence[int] = (6,), shared: MCPServer | None = None
) -> Any:
    """The freshness by week of one Detroit receiver's projections."""
    result = anyio.run(
        (shared or server(handler, now=AFTER_THE_GAME)).call_tool,
        "espn_get_projections",
        {"player_ids": [DETROIT * 100], "weeks": list(weeks)},
    )
    assert isinstance(result, CallToolResult)
    assert not result.is_error, result.content
    assert result.structured_content is not None
    (player,) = result.structured_content["result"]
    return player["freshness"]


@pytest.mark.usefixtures("configured")
def test_a_projection_after_a_game_espn_has_not_absorbed_says_so() -> None:
    asked, record = recorded(serving(*week_players(absorbed=False)))

    freshness = freshness_after_the_game(record, weeks=(CURRENT_WEEK, 6))

    (pool,) = [one for one in player_requests(asked) if freshness_read(one)]
    sent = player_filter(pool)
    assert sent["filterStatsForTopScoringPeriodIds"]["additionalValue"][:3] == [
        f"11{SEASON}{CURRENT_WEEK}",
        f"11{SEASON}6",
        f"11{SEASON}7",
    ]
    # A league answers with the week asked for alone; the template carries all.
    assert pool.url.path.endswith("/leaguedefaults/3")
    # The week's own projection is the pregame one, so only the next waits.
    assert freshness == {str(CURRENT_WEEK): "settled", "6": "likely stale"}


@pytest.mark.usefixtures("configured")
def test_a_settled_week_is_not_read_again() -> None:
    asked, record = recorded(serving(*week_players(absorbed=True)))
    shared = server(record, now=AFTER_THE_GAME)

    assert freshness_after_the_game(record, shared=shared) == {"6": "settled"}
    assert freshness_after_the_game(record, shared=shared) == {"6": "settled"}
    assert len([one for one in player_requests(asked) if freshness_read(one)]) == 1


@pytest.mark.usefixtures("configured")
def test_a_week_already_on_is_settled_while_the_rest_of_the_season_waits() -> None:
    # The rest of the season covers the weeks after the game as well, so it waits on
    # the game even where the week shown is its own.
    _, record = recorded(serving(*week_players(absorbed=False)))

    result = anyio.run(
        server(record, now=AFTER_THE_GAME).call_tool,
        "espn_get_projections",
        {"player_ids": [DETROIT * 100], "weeks": [CURRENT_WEEK]},
    )

    assert isinstance(result, CallToolResult)
    assert result.structured_content is not None
    (player,) = result.structured_content["result"]
    assert player["freshness"] == {str(CURRENT_WEEK): "settled"}
    assert player["rest_of_season_freshness"] == "likely stale"


@pytest.mark.usefixtures("configured")
def test_a_freshness_check_that_could_not_run_is_unchecked() -> None:
    players = serving(*week_players(absorbed=False))

    def failing(request: httpx.Request) -> httpx.Response:
        if request.url.params.get("view") == "kona_player_info" and freshness_read(
            request
        ):
            return httpx.Response(503)
        return players(request)

    assert freshness_after_the_game(failing) == {"6": "unchecked"}


@pytest.mark.usefixtures("configured")
def test_a_read_carrying_no_roles_to_compare_is_unchecked_not_unclear() -> None:
    # Without the coming weeks' projections every game is a coin flip, which
    # would read as a verdict about ESPN rather than about the read.
    bare = [
        {
            **one,
            "player": {
                **one["player"],
                "stats": [
                    stat
                    for stat in one["player"]["stats"]
                    if stat.get("scoringPeriodId") == CURRENT_WEEK
                ],
            },
        }
        for one in week_players(absorbed=False)
    ]

    assert freshness_after_the_game(serving(*bare)) == {"6": "unchecked"}


@pytest.mark.usefixtures("configured")
def test_a_final_whistle_snapshot_outweighs_what_one_read_suggests() -> None:
    # The coming weeks lean toward what each player saw, which one read takes
    # as absorbed. Nothing has moved since the whistle, which says otherwise.
    players = week_players(absorbed=True)
    end = KICKOFF + timedelta(hours=3)
    kept = {}
    for one in players:
        stats = {
            stat["scoringPeriodId"]: stat["stats"] for stat in one["player"]["stats"]
        }
        kept[one["id"]] = SnapshotPlayer(
            team=one["player"]["proTeamId"],
            position=one["player"]["defaultPositionId"],
            weeks={
                week: (stats[week]["58"], stats[week]["23"], 10.0) for week in (6, 7)
            },
        )
    open_snapshots().record(
        season=SEASON,
        snapshot=ProjectionSnapshot(
            game_id=NFL_GAME["id"],
            ended_at=end.timestamp(),
            taken_at=(end + timedelta(minutes=5)).timestamp(),
            players=kept,
        ),
    )

    assert freshness_after_the_game(serving(*players)) == {"6": "likely stale"}


PPR_ITEMS = [
    {"statId": 53, "points": 1.0, "isReverseItem": False, "pointsOverrides": {}},
    {"statId": 42, "points": 0.1, "isReverseItem": False, "pointsOverrides": {}},
]


def receiver_week(*, absorbed: bool) -> MockHandler:
    """The week's players, the first a receiver who beat his projection by four
    catches and 80 yards, in a league paying a point a catch."""
    players = week_players(absorbed=absorbed)
    star = players[0]
    for stat in star["player"]["stats"]:
        if stat["scoringPeriodId"] == CURRENT_WEEK and stat["statSourceId"] == 1:
            stat["stats"] = {**stat["stats"], "53": 5.0, "42": 60.0}
        elif stat["scoringPeriodId"] == CURRENT_WEEK:
            stat["stats"] = {**stat["stats"], "53": 9.0, "42": 140.0}
    star["player"]["defaultPositionId"] = RECEIVER
    served = serving(*players)
    league = league_body(
        scoring_period=CURRENT_WEEK,
        current_matchup=CURRENT_WEEK,
        first_period=1,
        final_period=17,
        lineup_slot_counts={"0": 1, "2": 2, "23": 1, "20": 6},
        scoring_items=PPR_ITEMS,
    )

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.params["view"] == "mSettings":
            return httpx.Response(200, json=league)
        return served(request)

    return handler


def estimate(handler: MockHandler, **asked: Any) -> Any:
    result = anyio.run(
        server(handler, now=AFTER_THE_GAME).call_tool,
        "espn_get_projections",
        {"player_ids": [DETROIT * 100], "weeks": [CURRENT_WEEK, 6], **asked},
    )
    assert isinstance(result, CallToolResult)
    assert not result.is_error, result.content
    assert result.structured_content is not None
    (player,) = result.structured_content["result"]
    return player


@pytest.mark.usefixtures("configured")
def test_a_projection_still_missing_its_game_gets_an_estimate_when_asked() -> None:
    player = estimate(receiver_week(absorbed=False), estimate_pending=True)

    # Catches move about 0.14 of their surprise and yards about 0.1.
    move = 0.137 * 4 * 1.0 + 0.098 * 80 * 0.1
    assert player["freshness"]["6"] == "likely stale"
    assert player["estimated"] == {"6": pytest.approx(10.0 + move)}
    assert player["estimated_per_game"] == pytest.approx(10.0 + move)


@pytest.mark.usefixtures("configured")
def test_no_estimate_unasked_or_once_the_game_is_in() -> None:
    unasked = estimate(receiver_week(absorbed=False))
    settled = estimate(receiver_week(absorbed=True), estimate_pending=True)

    assert (unasked["estimated"], unasked["estimated_per_game"]) == ({}, None)
    assert settled["freshness"]["6"] == "settled"
    assert (settled["estimated"], settled["estimated_per_game"]) == ({}, None)
