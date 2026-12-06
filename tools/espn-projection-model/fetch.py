"""Download one season's stored weekly lines with every stat, its players and
its schedule from ESPN, without credentials.

Three reads: ESPN's PPR league template's player pool, which carries every
player's stored line for every week (statSourceId 0 the result, 1 the
projection as it last stood), the season's pro team schedules, and each
regular-season week's scoreboard for the games played at a neutral site."""

import argparse
import gzip
import json
import time
import urllib.request

GAME = "https://lm-api-reads.fantasy.espn.com/apis/v3/games/ffl/seasons/{season}"
POOL = GAME + "/segments/0/leaguedefaults/3?view=kona_player_info"
POOL_FILTER = {
    "players": {"filterStatus": {"value": ["FREEAGENT", "WAIVERS", "ONTEAM"]}}
}
SCHEDULE = GAME + "?view=proTeamSchedules_wl"
SCOREBOARD = (
    "https://site.api.espn.com/apis/site/v2/sports/football/nfl/scoreboard"
    "?dates={season}&seasontype=2&week={week}"
)
"""This host refuses some User-Agent strings and answers urllib's own, which is
why no request here sets one."""


def fetch(url, headers=None):
    request = urllib.request.Request(
        url, headers={"Accept-Encoding": "gzip", **(headers or {})}
    )
    with urllib.request.urlopen(request, timeout=600) as response:
        body = response.read()
        if response.headers.get("Content-Encoding") == "gzip":
            body = gzip.decompress(body)
    return json.loads(body)


def players_and_rows(pool, season):
    """{player id: [name, position id]} and every weekly line as
    [player id, week, source, points, pro team id, {stat id: value}]."""
    players = {}
    rows = []
    for entry in pool["players"]:
        player = entry["player"]
        players[player["id"]] = [
            player.get("fullName"),
            player.get("defaultPositionId"),
        ]
        for line in player.get("stats") or ():
            if (
                line.get("seasonId") != season
                or line.get("statSplitTypeId") != 1
                or not line.get("scoringPeriodId")
            ):
                continue
            rows.append(
                [
                    player["id"],
                    line["scoringPeriodId"],
                    line.get("statSourceId"),
                    line.get("appliedTotal"),
                    line.get("proTeamId"),
                    line.get("stats") or {},
                ]
            )
    return players, rows


def neutral_games(scoreboards):
    """ESPN event ids of the games played at a neutral site."""
    return {
        int(event["id"])
        for board in scoreboards
        for event in board.get("events", ())
        if event["competitions"][0].get("neutralSite")
    }


def teams(schedule, neutral):
    """{pro team id: {abbrev, games: {week: [[kickoff ms, home, away,
    neutral]]}}}."""
    out = {}
    for team in schedule["settings"]["proTeams"]:
        games = {}
        for week, listed in (team.get("proGamesByScoringPeriod") or {}).items():
            games[week] = [
                [g["date"], g["homeProTeamId"], g["awayProTeamId"], g["id"] in neutral]
                for g in listed
            ]
        out[team["id"]] = {"abbrev": team.get("abbrev"), "games": games}
    return out


def weeks_of(schedule):
    return sorted(
        {
            int(week)
            for team in schedule["settings"]["proTeams"]
            for week in team.get("proGamesByScoringPeriod") or {}
        }
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("season", type=int)
    parser.add_argument("out", help="gzipped JSON file to write")
    args = parser.parse_args()
    fetched = time.time()
    pool = fetch(
        POOL.format(season=args.season),
        {"X-Fantasy-Filter": json.dumps(POOL_FILTER)},
    )
    players, rows = players_and_rows(pool, args.season)
    schedule = fetch(SCHEDULE.format(season=args.season))
    boards = [
        fetch(SCOREBOARD.format(season=args.season, week=week))
        for week in weeks_of(schedule)
    ]
    neutral = neutral_games(boards)
    data = {
        "season": args.season,
        "fetched": fetched,
        "players": players,
        "rows": rows,
        "teams": teams(schedule, neutral),
    }
    with gzip.open(args.out, "wt", encoding="utf-8") as file:
        json.dump(data, file)
    print(
        f"{args.season}: {len(players)} players, {len(rows)} weekly lines,"
        f" {len(boards)} weeks, {len(neutral)} neutral-site games"
    )


if __name__ == "__main__":
    main()
