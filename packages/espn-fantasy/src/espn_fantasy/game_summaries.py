"""What each NFL game showed, counted the way ESPN's projection model counts
it, from the game summaries and scoreboards ESPN serves on its Site host,
which needs no login."""

import re
from collections import Counter
from collections.abc import Collection, Mapping
from dataclasses import dataclass
from typing import Any

from .transport import EspnHttpClient, EspnUnreadableError

SITE = "https://site.api.espn.com/apis/site/v2/sports/football/nfl"
GAME_SUMMARY = "game_summary"
SCOREBOARD = "scoreboard"

_NAME = r"((?:[A-Z][a-z]*\.)+ ?[A-Z][A-Za-z'.\-]+(?: (?:Jr\.|Sr\.|II|III|IV|V))?)"
_SUFFIX = re.compile(r" (?:Jr\.|Sr\.|II|III|IV|V)$")
_ACTION = re.compile(_NAME + r" (pass |sacked|scrambles|spiked)")
_DIRECT_SNAP = re.compile(r"Direct snap to " + _NAME)
_NAMED_TARGET = re.compile(
    r" pass (?:incomplete )?(?:short|deep)? ?(?:left|right|middle)? ?"
    r"(?:to|intended for) " + _NAME
)
_SPECIAL_TEAMS = re.compile(r"\((?:Punt|Field Goal) formation\)")
_TWO_POINT = re.compile(r"TWO-POINT CONVERSION ATTEMPT", re.IGNORECASE)
_FIELD_GOAL = frozenset({"Field Goal Good", "Field Goal Missed", "Blocked Field Goal"})
_SACK = frozenset({"Sack", "Sack Opp Fumble Recovery"})


@dataclass(frozen=True, slots=True)
class ClubGame:
    """One club's side of a game."""

    club: int
    opponent: int
    drives: int
    """Drives holding an offensive play or a field-goal try."""

    passing_tds: int
    rushing_tds: int
    other_tds: int
    """Every other touchdown the club scored: returns, recoveries, defence."""

    two_point_tries: int
    attempts: int
    completions: int
    carries: int
    sacks: int
    passing_yards: float
    rushing_yards: float
    interceptions: int
    scrimmage_plays: int


@dataclass(frozen=True, slots=True)
class PasserGame:
    """A quarterback's counts from a game, with the plays another player
    snapped taken off and the trick passes thrown on his snaps put on."""

    club: int
    attempts: int
    completions: int
    dropbacks: int
    scrambles: int
    targets: int


@dataclass(frozen=True, slots=True)
class Touches:
    carries: int
    receptions: int
    fumbles: int


@dataclass(frozen=True, slots=True)
class GameSummary:
    game_id: int
    final: bool
    clubs: Mapping[int, ClubGame]
    passers: Mapping[int, PasserGame]
    """By player id."""

    touches: Mapping[int, Touches]
    """By player id."""


@dataclass(frozen=True, slots=True)
class ScoreboardGame:
    game_id: int
    final: bool
    neutral_site: bool


@dataclass(slots=True)
class _Box:
    club: Counter[str]
    passers: dict[int, Counter[str]]
    names: dict[int, tuple[str, str]]


def _boxes(payload: Any) -> tuple[dict[int, _Box], dict[int, Touches]]:
    boxes: dict[int, _Box] = {}
    touched: dict[int, Counter[str]] = {}
    for side in payload["boxscore"]["players"]:
        box = boxes.setdefault(int(side["team"]["id"]), _Box(Counter(), {}, {}))
        for category in side["statistics"]:
            for row in category["athletes"]:
                athlete = row["athlete"]
                player = int(athlete["id"])
                box.names[player] = (
                    athlete.get("firstName") or "",
                    _SUFFIX.sub("", athlete.get("lastName") or ""),
                )
                stats = dict(zip(category["labels"], row["stats"], strict=True))
                mine = touched.setdefault(player, Counter())
                match category["name"]:
                    case "passing":
                        completions, attempts = stats["C/ATT"].split("/")
                        sacks = int(stats["SACKS"].split("-")[0])
                        passer = box.passers.setdefault(player, Counter())
                        for counter in (box.club, passer):
                            counter["attempts"] += int(attempts)
                            counter["completions"] += int(completions)
                            counter["sacks"] += sacks
                        box.club["passing_yards"] += int(stats["YDS"])
                        box.club["interceptions"] += int(stats["INT"])
                        box.club["passing_tds"] += int(stats["TD"])
                    case "rushing":
                        box.club["carries"] += int(stats["CAR"])
                        box.club["rushing_yards"] += int(stats["YDS"])
                        box.club["rushing_tds"] += int(stats["TD"])
                        mine["carries"] += int(stats["CAR"])
                    case "receiving":
                        mine["receptions"] += int(stats["REC"])
                    case "fumbles":
                        mine["fumbles"] += int(stats["FUM"])
                    case _:
                        pass
    touches = {
        p: Touches(c["carries"], c["receptions"], c["fumbles"])
        for p, c in touched.items()
    }
    return boxes, touches


def _athlete(name: str, names: Mapping[int, tuple[str, str]]) -> int | None:
    """The athlete a play-text name ('J.Allen', 'Mi.Wilson') names among a
    club's box-score athletes, where exactly one fits."""
    name = name.replace(" ", "")
    if name.endswith(".") and not name.endswith(("Jr.", "Sr.")):
        name = name[:-1]
    found = re.match(r"((?:[A-Z][a-z]*\.)+)([A-Z].*)$", _SUFFIX.sub("", name))
    if found is None:
        return None
    initials, last = found.group(1).split(".")[0], _SUFFIX.sub("", found.group(2))
    fits = [
        p
        for p, (first, surname) in names.items()
        if surname.replace(" ", "") == last and first.startswith(initials)
    ]
    return fits[0] if len(fits) == 1 else None


def parse_game_summary(payload: Any, quarterbacks: Collection[int]) -> GameSummary:
    """A game summary. `quarterbacks` are the players ESPN lists at the
    position: a pass anyone else throws on a quarterback's snap is his."""
    competition = payload["header"]["competitions"][0]
    first, second = (int(c["team"]["id"]) for c in competition["competitors"])
    opponent = {first: second, second: first}
    boxes, touches = _boxes(payload)
    for team in payload["boxscore"]["teams"]:
        for stat in team["statistics"]:
            if stat["name"] == "totalOffensivePlays":
                boxes[int(team["team"]["id"])].club["scrimmage_plays"] = int(
                    stat["displayValue"]
                )

    # A scoring play worth six or more is a touchdown, which counts returns and
    # recoveries the box score has no column for.
    scored: Counter[int] = Counter()
    scorer: dict[str, int] = {}
    home = away = 0
    for play in payload.get("scoringPlays", []):
        gain = max(play["homeScore"] - home, play["awayScore"] - away)
        home, away = play["homeScore"], play["awayScore"]
        scorer[str(play["id"])] = int(play["team"]["id"])
        if gain >= 6:
            scored[int(play["team"]["id"])] += 1

    plays: dict[int, Counter[str]] = {}
    seen: set[tuple[int, str, str, int]] = set()
    for drive in payload["drives"]["previous"]:
        club = int(drive["team"]["id"])
        if drive.get("offensivePlays", 0) > 0 or any(
            p["type"]["text"] in _FIELD_GOAL for p in drive["plays"]
        ):
            boxes[club].club["drives"] += 1
        on_field: int | None = None
        for play in drive["plays"]:
            text = play["text"]
            offence = int((play.get("start") or {}).get("team", {}).get("id") or club)
            after = (play.get("pointAfterAttempt") or {}).get("text") or ""
            if (
                _TWO_POINT.search(text) or after.startswith("Two Point")
            ) and "No Play" not in text:
                boxes[scorer.get(str(play["id"]), offence)].club["two_point_tries"] += 1
            text = _TWO_POINT.split(text)[0]
            # A nullified play credits nobody, and a fake punt or field goal no
            # quarterback.
            if "No Play" in text or _SPECIAL_TEAMS.search(text):
                continue
            action = _ACTION.search(text)
            names = boxes[offence].names if offence in boxes else {}
            thrower = None if action is None else _athlete(action.group(1), names)
            if action is None or thrower is None:
                continue
            kind, play_type = action.group(2).strip(), play["type"]["text"]
            # ESPN sometimes keeps a revised play beside the original.
            key = (
                play["period"]["number"],
                play["clock"]["displayValue"],
                play_type,
                thrower,
            )
            if key in seen:
                continue
            seen.add(key)
            snap = _DIRECT_SNAP.search(text)
            snapper = None if snap is None else _athlete(snap.group(1), names)
            if thrower in quarterbacks and snapper in (None, thrower):
                on_field = thrower
            # The play type carries the final ruling where a review overturned
            # the call the text describes first.
            sacked = kind == "sacked" or play_type in _SACK
            attempt = kind in ("pass", "spiked") and not sacked
            named = (
                attempt and kind == "pass" and _NAMED_TARGET.search(text) is not None
            )
            own = plays.setdefault(thrower, Counter())
            own["scrambles"] += kind == "scrambles"
            own["spikes"] += kind == "spiked"
            own["receiverless"] += attempt and kind == "pass" and not named
            if snapper is not None and snapper != thrower and thrower in quarterbacks:
                own["attempts"] -= attempt
                own["dropbacks"] -= 1
                own["targets"] -= named
                own["scrambles"] -= kind == "scrambles"
            elif snapper is None and thrower not in quarterbacks and attempt:
                passers = boxes[offence].passers
                snapped = on_field or max(
                    (p for p in passers if p in quarterbacks),
                    key=lambda p: passers[p]["attempts"],
                    default=None,
                )
                if snapped is not None:
                    credit = plays.setdefault(snapped, Counter())
                    credit["attempts"] += 1
                    credit["dropbacks"] += 1
                    credit["targets"] += named

    passer_games: dict[int, PasserGame] = {}
    for club, box in boxes.items():
        for player, counts in box.passers.items():
            if player not in quarterbacks:
                continue
            own = plays.get(player, Counter())
            attempts = counts["attempts"]
            passer_games[player] = PasserGame(
                club=club,
                attempts=attempts + own["attempts"],
                completions=counts["completions"],
                dropbacks=attempts
                - own["spikes"]
                + counts["sacks"]
                + own["scrambles"]
                + own["dropbacks"],
                scrambles=own["scrambles"],
                targets=attempts - own["spikes"] - own["receiverless"] + own["targets"],
            )
    clubs = {
        club: ClubGame(
            club=club,
            opponent=opponent[club],
            drives=box.club["drives"],
            passing_tds=box.club["passing_tds"],
            rushing_tds=box.club["rushing_tds"],
            other_tds=scored[club] - box.club["passing_tds"] - box.club["rushing_tds"],
            two_point_tries=box.club["two_point_tries"],
            attempts=box.club["attempts"],
            completions=box.club["completions"],
            carries=box.club["carries"],
            sacks=box.club["sacks"],
            passing_yards=float(box.club["passing_yards"]),
            rushing_yards=float(box.club["rushing_yards"]),
            interceptions=box.club["interceptions"],
            scrimmage_plays=box.club["scrimmage_plays"],
        )
        for club, box in boxes.items()
    }
    status = competition.get("status", {}).get("type", {})
    return GameSummary(
        game_id=int(payload["header"]["id"]),
        final=bool(status.get("completed")),
        clubs=clubs,
        passers=passer_games,
        touches=touches,
    )


def parse_scoreboard(payload: Any) -> tuple[ScoreboardGame, ...]:
    games = []
    for event in payload["events"]:
        competition = event["competitions"][0]
        games.append(
            ScoreboardGame(
                game_id=int(event["id"]),
                final=bool(event["status"]["type"]["completed"]),
                neutral_site=bool(competition.get("neutralSite")),
            )
        )
    return tuple(games)


async def read_game_summary(
    http: EspnHttpClient, game_id: int, quarterbacks: Collection[int], *, max_age: float
) -> GameSummary:
    """One game's summary by its ESPN event id, the id the fantasy schedule
    gives the same game."""
    answer = await http.get_json(
        operation=GAME_SUMMARY,
        url=f"{SITE}/summary",
        params={"event": str(game_id)},
        max_age=max_age,
    )
    try:
        return parse_game_summary(answer.payload, quarterbacks)
    except (AttributeError, KeyError, TypeError, ValueError, StopIteration) as failure:
        raise EspnUnreadableError(
            GAME_SUMMARY, f"unusable body: {failure}"
        ) from failure


async def read_scoreboard(
    http: EspnHttpClient, *, season: int, season_type: int, week: int, max_age: float
) -> tuple[ScoreboardGame, ...]:
    """The games of one week: `season_type` 2 the regular season, 3 the
    playoffs, whose weeks run from the wild-card round."""
    answer = await http.get_json(
        operation=SCOREBOARD,
        url=f"{SITE}/scoreboard",
        params={
            "dates": str(season),
            "seasontype": str(season_type),
            "week": str(week),
        },
        max_age=max_age,
    )
    try:
        return parse_scoreboard(answer.payload)
    except (AttributeError, KeyError, TypeError, ValueError) as failure:
        raise EspnUnreadableError(SCOREBOARD, f"unusable body: {failure}") from failure
