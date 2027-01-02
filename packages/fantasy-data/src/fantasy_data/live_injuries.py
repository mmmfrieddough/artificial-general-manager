"""Resolve reports available at one read of a live game, before assigning any
of the remaining work. A report can name a player with no credit on the play.
"""

import re
from collections import defaultdict
from collections.abc import Mapping, Sequence
from dataclasses import replace
from typing import Any

from fantasy_engine.nfl_model import Opportunity, Snapshot
from fantasy_engine.projection_model import QB, RB, TE, WR
from fantasy_state import PlayReportChange, SqliteHistory

# Such as `DET-A.St. Brown was injured`: a last name can hold spaces.
ANNOUNCEMENT = re.compile(
    r"\b([A-Z0-9]{2,3})-(?:\d+-)?(\w+\.(?:[\w'’]+\.? ){0,2}[\w'’-]+)"
    r" (was injured|has returned)\b"
)
_OUT = re.compile(
    r"\b(?:won't|will not) return\b|\bruled\b[^.]*?\bout for (?:the )?(?:rest|remainder)\b",
    re.IGNORECASE,
)
_BACK = re.compile(
    r"\b(?:returned to|is back in)\b[^.]*\b(?:game|contest|action|field)\b",
    re.IGNORECASE,
)
_HURT = re.compile(
    r"\b(?:questionable|doubtful) to return\b|\bevaluated for a (?:\w+ )?concussion\b|\b(?:sustained|suffered|exited|left|evaluated)\b.*\b(?:game|contest)\b",
    re.IGNORECASE,
)


_SUFFIXES = ("Jr", "Sr", "II", "III", "IV", "V")
_DESIGNATIONS = ("out", "questionable", "doubtful")

type Mention = tuple[str, str, str]


def _letters(name: str) -> str:
    return re.sub(r"[^a-z]", "", name.lower())


def _words(name: str) -> list[str]:
    words = name.split()
    return words[:-1] if words[-1].rstrip(".") in _SUFFIXES else words


def announced_player(
    called: str, team: Mapping[int, str], plays: Mapping[int, Mapping[str, Any]]
) -> int | None:
    """The player a play's text calls this, such as `A.St. Brown`, or nobody
    where it could be more than one. Teammates who share a last name get longer
    initials, `Bi.Robinson` and `Br.Robinson`, and the plays already credited
    to a player show which are his."""
    initials, rest = called.split(".", 1)
    last = " ".join(_words(rest))
    written = re.compile(rf"\b(\w+)\.{re.escape(last)}\b")
    credited, fits = [], []
    for pid, name in team.items():
        _, *after = _words(name)
        # `M.Carter II` can be a teammate of Michael Carter's.
        if last != rest and name.split()[-1] != rest.split()[-1]:
            continue
        # `St. Brown` is a last name, and `Michael` in `J. Michael Sturdivant` is not.
        if _letters(last) not in map(_letters, (" ".join(after), *after[-1:])):
            continue
        known: set[str] = set()
        for play in plays.values():
            if any(one["athlete"] == pid for one in play.get("participants", ())):
                # An announcement on his play can name a teammate, and two forms
                # of the last name do not say which is his.
                text = ANNOUNCEMENT.sub("", play.get("text", ""))
                forms = set(written.findall(text))
                if len(forms) == 1:
                    known |= forms
        if initials in known:
            credited.append(pid)
        if (not known or initials in known) and _letters(name).startswith(
            initials.lower()
        ):
            fits.append(pid)
    found = fits or credited
    if len(found) > 1:
        found = [pid for pid in found if pid in credited]
    return found[0] if len(found) == 1 else None


def _reports(changes: Sequence[PlayReportChange]) -> dict[int, dict[Mention, int]]:
    # A new description supersedes the old one even when it first comes from
    # another source. A lagging copy of the old name must not undo a correction.
    current: dict[int, dict[Mention, int]] = {}
    seen: dict[int, set[frozenset[Mention]]] = defaultdict(set)
    sources: dict[tuple[int, str], frozenset[Mention]] = {}
    for change in changes:
        play = change.play_id
        key = play, change.source
        mentions = frozenset(ANNOUNCEMENT.findall(change.text or ""))
        before = current.get(play, {})
        revised = sources.get(key) == before.keys()
        if revised or (mentions and mentions not in seen[play]):
            current[play] = {m: before.get(m, change.attempt_id) for m in mentions}
        seen[play].add(mentions)
        sources[key] = mentions
    return current


def _bare(report: Mapping[str, Any]) -> bool:
    """Whether the report is a designation alone, with no written note."""
    return (report.get("shortComment") or "").strip().lower() in ("", *_DESIGNATIONS)


def _note(report: Mapping[str, Any], week: int, *, started: bool) -> str | None:
    text = str(report.get("shortComment") or "").replace("’", "'").strip()
    # Look at the ruling itself, before any follow-up about next week.
    clause = re.split(
        r"[,;]|\band (?:will|is|could|should|may)\b",
        text,
        maxsplit=1,
        flags=re.IGNORECASE,
    )[0]
    named = re.search(r"\bWeek (\d+)\b", clause, re.IGNORECASE)
    if (named and int(named[1]) != week) or re.search(
        r"\bnext (?:week|game|[A-Za-z]+day)\b", clause, re.IGNORECASE
    ):
        return None
    if _OUT.search(clause):
        return "out"
    if _BACK.search(clause):
        return "back"
    tag = (report.get("status") or text).lower()
    if _HURT.search(clause) or (started and tag in _DESIGNATIONS and _bare(report)):
        return "out" if tag == "out" else "hurt"
    return None


def with_reports(
    history: SqliteHistory,
    snapshot: Snapshot,
    *,
    season: int,
    week: int,
    at: int,
    plays: Mapping[int, Mapping[str, Any]],
    clubs: Mapping[str, int],
    downs: Mapping[int, tuple[int, Opportunity]],
) -> Snapshot:
    game = int(snapshot.key)
    arrivals = history.play_arrivals(season=season, game_id=game, until=at)
    first = min(arrivals.values())
    players = history.players_at(season=season, at=first, player_ids=snapshot.positions)
    teams = tuple(
        {pid: name for pid in roster if pid in players and (name := players[pid].name)}
        for roster in snapshot.sides
    )

    reports = _reports(
        history.play_report_changes(season=season, game_id=game, until=at)
    )
    # Older recordings have just the merged description.
    for play, fields in plays.items():
        if play not in reports:
            reports[play] = dict.fromkeys(
                ANNOUNCEMENT.findall(fields.get("text", "")), arrivals[play]
            )

    # Anchor a note to the last play already known on receipt. A later read
    # can backfill a drive or correct its stats without the player returning.
    news: dict[int, list[tuple[int, int, str, str]]] = defaultdict(list)

    for play, mentions in reports.items():
        for (club, name, kind), attempt in mentions.items():
            if (side := clubs.get(club)) is None:
                continue
            if (named := announced_player(name, teams[side], plays)) is not None:
                event = "injury" if kind == "was injured" else "back"
                news[play].append((attempt, named, event, "play"))

    def add(attempt: int, pid: int, event: str, source: str = "pool") -> None:
        last = max(play for play, read in arrivals.items() if read <= attempt)
        news[last].append((attempt, pid, event, source))

    tags = {pid: player.injury_status for pid, player in players.items()}
    cleared: set[int] = set()
    for change in history.player_changes(
        season=season, player_ids=players, after=first, until=at
    ):
        pid, tag = change.player_id, change.injury_status
        was = tags.get(pid)
        if tag != was:
            tags[pid] = tag
            if tag == "OUT":
                add(change.attempt_id, pid, "out")
            elif tag in ("QUESTIONABLE", "DOUBTFUL"):
                add(change.attempt_id, pid, "injury" if pid in cleared else "hurt")
            elif tag == "ACTIVE" and was in ("QUESTIONABLE", "DOUBTFUL", "OUT"):
                cleared.add(pid)
                add(change.attempt_id, pid, "back")

    notes: dict[int, tuple[object, str, bool]] = {}
    for note in history.live_injury_changes(season=season, game_id=game, until=at):
        if note.attempt_id < first or not note.report:
            continue
        note_event = _note(note.report, week, started=note.attempt_id > first)
        if note_event is None:
            continue
        pid = note.player_id
        identity = note.report.get("id") or note.report.get("shortComment")
        bare = _bare(note.report)
        previous = notes.get(pid)
        if previous is None or previous[:2] != (identity, note_event):
            notes[pid] = identity, note_event, bare
            if note_event == "hurt" and previous and previous[0] != identity:
                # ESPN often gives a bare designation first, then a written note
                # on the same injury under another id.
                note_event = "hurt" if previous[2] and not bare else "injury"
            add(note.attempt_id, pid, note_event, "note")

    injured: dict[int, int] = {}
    unannounced: set[int] = set()
    rulings: dict[int, set[str]] = defaultdict(set)
    back: set[int] = set()
    opportunities: tuple[list[Opportunity], list[Opportunity]] = ([], [])
    passer_start = [0, 0]

    def returned(pid: int) -> None:
        if pid not in back and snapshot.positions[pid] == QB:
            # Passes during the absence no longer tell us who will start the next down.
            side = int(pid in snapshot.sides[1])
            passer_start[side] = len(opportunities[side])
        injured.pop(pid, None)
        unannounced.discard(pid)
        rulings.pop(pid, None)
        back.add(pid)

    for play in sorted(plays.keys() | news.keys()):
        for one in plays.get(play, {}).get("participants", ()):
            if (
                one["type"] in ("passer", "rusher", "receiver", "returner")
                and one["athlete"] in injured
            ):
                returned(one["athlete"])
        if play in downs:
            side, down = downs[play]
            if injured:
                missing = frozenset(
                    pid for pid in injured if pid in snapshot.sides[side]
                )
                for pid in missing:
                    injured[pid] += 1
                down = replace(down, missing=missing)
            opportunities[side].append(down)
        for _, pid, event, source in sorted(news.get(play, ()), key=lambda row: row[0]):
            if snapshot.positions.get(pid) not in (QB, RB, TE, WR):
                continue
            # A new injury can follow a return. A delayed update on the
            # original injury ("hurt") cannot undo that return.
            if event == "injury":
                back.discard(pid)
            if event == "out":
                rulings[pid].add(source)
                back.discard(pid)
            else:
                rulings[pid].discard(source)
            if event == "back":
                if source != "pool" or not rulings[pid]:
                    returned(pid)
            elif pid not in back:
                if source == "play":
                    unannounced.discard(pid)
                elif pid not in injured:
                    unannounced.add(pid)
                injured.setdefault(pid, 0)

    def recent(side: int) -> tuple[int, ...]:
        downs = opportunities[side][passer_start[side] :]
        return tuple(d.passer for d in downs if d.passer)[-3:]

    return replace(
        snapshot,
        injuries={
            pid: None if rulings[pid] else count for pid, count in injured.items()
        },
        unannounced=frozenset(unannounced),
        returned=frozenset(back),
        recent_passers=(recent(0), recent(1)),
        opportunities=(tuple(opportunities[0]), tuple(opportunities[1])),
        passer_start=(passer_start[0], passer_start[1]),
    )
