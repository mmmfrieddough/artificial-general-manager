"""Measure the identity evidence NFL.com's weekly injury report carries.

Supplies the figures in docs/research/nfl-com-source-review.md.
"""

import argparse
import collections
import html
import json
import os
import re
import sys
import time
import unicodedata
import urllib.error
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
PAGES = os.path.join(HERE, "pages")

UA = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/139.0.0.0 Safari/537.36"
)
URL = "https://www.nfl.com/injuries/league/{season}/REG{week}"

FANTASY_POSITIONS = {"QB", "RB", "WR", "TE", "K"}
SUFFIXES = re.compile(r"\b(jr|sr|ii|iii|iv|v)$")
WEEKDAY = re.compile(
    r"(MONDAY|TUESDAY|WEDNESDAY|THURSDAY|FRIDAY|SATURDAY|SUNDAY)", re.IGNORECASE
)


def weekly_request(season, week):
    return urllib.request.Request(
        URL.format(season=season, week=week),
        headers={"User-Agent": UA, "Accept": "text/html"},
    )


def fetch(season, week, refresh):
    # The page offers no ETag or Last-Modified and ignores If-Modified-Since,
    # so a cached copy is the only way not to transfer the whole 400 KB again.
    path = os.path.join(PAGES, f"{season}_reg{week}.html")
    if os.path.exists(path) and not refresh:
        with open(path, encoding="utf-8") as cached:
            return cached.read()
    request = weekly_request(season, week)
    with urllib.request.urlopen(request, timeout=60) as response:
        raw = response.read()
    body = raw.decode("utf-8", "replace")
    os.makedirs(PAGES, exist_ok=True)
    with open(path, "w", encoding="utf-8") as out:
        out.write(body)
    print(f"  fetched {season} week {week}: {len(raw)} bytes", file=sys.stderr)
    time.sleep(1.5)
    return body


def text(fragment):
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", fragment))).strip()


def normalize(name):
    folded = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode()
    folded = folded.lower().replace(".", "").replace("'", "").replace("-", " ")
    return re.sub(r"\s+", " ", folded).strip()


def initial_and_surname(name):
    parts = normalize(name).split()
    return " ".join([parts[0][:1]] + parts[1:]) if parts else ""


def parse(page, week):
    """The scaffold renders even when no report is filed, so it is counted apart."""
    start = page.find("nfl-o-injury-report__wrap")
    if start < 0:
        return None
    body = page[start:]
    scaffold = len(re.findall(r'class="nfl-c-matchup-strip__game"', body))
    rows = []
    tables = 0
    headings_without_table = []
    units = re.split(
        r'(<h2 class="d3-o-section-title">.*?</h2>'
        r'|<section class="nfl-o-injury-report__unit">)',
        body,
    )
    day = None
    for index, part in enumerate(units):
        if part.startswith('<h2 class="d3-o-section-title">'):
            heading = text(part)
            day = heading if WEEKDAY.match(heading) else day
            continue
        if not part.startswith('<section class="nfl-o-injury-report__unit">'):
            continue
        unit = units[index + 1] if index + 1 < len(units) else ""
        abbreviations = re.findall(
            r'nfl-c-matchup-strip__team-abbreviation">\s*(\w+)\s*</span>', unit
        )
        away, home = (abbreviations + [None, None])[:2]
        # A heading whose table is missing must not absorb the next team's rows,
        # which is the partial-publication case.
        blocks = re.split(
            r'<div class="d3-o-section-sub-title"><span>(.*?)</span></div>',
            unit,
            flags=re.DOTALL,
        )
        for position in range(1, len(blocks), 2):
            team = text(blocks[position])
            table = re.search(r"<table.*?</table>", blocks[position + 1], re.DOTALL)
            if not table:
                headings_without_table.append((week, team))
                continue
            tables += 1
            for row in re.finditer(r"<tr[^>]*>(.*?)</tr>", table.group(0), re.DOTALL):
                cells = re.findall(r"<td[^>]*>(.*?)</td>", row.group(1), re.DOTALL)
                if len(cells) != 5:
                    continue
                slug = re.search(r'href="/players/([^/"]+)/?"', cells[0])
                rows.append(
                    {
                        "week": week,
                        "day": day,
                        "away": away,
                        "home": home,
                        "team": team,
                        "player": text(cells[0]),
                        "slug": slug.group(1) if slug else None,
                        "position": text(cells[1]),
                        "injury": text(cells[2]),
                        "practice": text(cells[3]),
                        "game_status": text(cells[4]),
                    }
                )
    return {
        "rows": rows,
        "games": scaffold,
        "tables": tables,
        "headings_without_table": headings_without_table,
    }


def report(rows, pages):
    def line(label, value):
        print(f"{label:<46} {value}")

    unreadable = sorted(w for w, page in pages.items() if page is None)
    readable = [page for page in pages.values() if page is not None]

    print("\n## Coverage")
    line("rows", len(rows))
    line("weeks with rows", len({r["week"] for r in rows}))
    line("games rendered in the scaffold", sum(p["games"] for p in readable))
    line("tables", sum(p["tables"] for p in readable))
    starved = [pair for p in readable for pair in p["headings_without_table"]]
    line("team headings", sum(p["tables"] for p in readable) + len(starved))
    if starved:
        line("team headings with no table", len(starved))
        print(f"    {sorted(starved)[:6]}")
        print("    a heading with no table is unpublished, not injury-free")
    if unreadable:
        line("weeks whose report wrapper was not found", unreadable)
        print("    the page did not parse at all: a redesign, a challenge page,")
        print("    or a bad capture. Not the same as an unpublished week.")

    if not rows:
        if any(p["games"] for p in readable):
            print(
                "\nA scaffold rendered with no tables in it. That is the "
                "FR-DATA-014 case:\nunknown, not empty."
            )
        else:
            print(
                "\nNothing parsed, and no scaffold. Do not read this as an empty week."
            )
        return

    unlinked = [r for r in rows if not r["slug"]]
    linked = [r for r in rows if r["slug"]]
    by_slug = collections.defaultdict(set)
    by_name = collections.defaultdict(set)
    for row in linked:
        by_slug[row["slug"]].add(row["player"])
        by_name[row["player"]].add(row["slug"])

    scoped = sum(1 for r in rows if r["away"] and r["home"] and r["day"])
    line("rows carrying game scope (day, both teams)", f"{scoped} of {len(rows)}")

    print("\n## Provider identity")
    line("rows with no player link", len(unlinked))
    if unlinked:
        print("    every figure below counts only the linked rows")
    line("distinct slugs", len(by_slug))
    line("distinct display names", len(by_name))
    line(
        "slugs mapping to >1 display name",
        sum(1 for v in by_slug.values() if len(v) > 1),
    )
    line(
        "display names mapping to >1 slug",
        sum(1 for v in by_name.values() if len(v) > 1),
    )
    line(
        "slugs carrying a numeric disambiguator",
        sum(1 for s in by_slug if re.search(r"-\d+$", s or "")),
    )
    line(
        "rows per player per week is at most one",
        len({(r["week"], r["slug"]) for r in rows}) == len(rows),
    )

    print("\n## Name ambiguity within a week")
    for label, key in (
        ("normalized full name", lambda r: normalize(r["player"])),
        (
            "normalized full name, suffix stripped",
            lambda r: SUFFIXES.sub("", normalize(r["player"])).strip(),
        ),
        ("first initial plus surname", lambda r: initial_and_surname(r["player"])),
    ):
        grouped = collections.defaultdict(set)
        for row in linked:
            grouped[(row["week"], key(row))].add(row["slug"])
        line(f"collisions on {label}", sum(1 for v in grouped.values() if len(v) > 1))

    print("\n## Attributes that move")
    teams = collections.defaultdict(set)
    positions = collections.defaultdict(set)
    for row in linked:
        teams[row["slug"]].add(row["team"])
        positions[row["slug"]].add(row["position"])
    line(
        "players appearing under >1 team", sum(1 for v in teams.values() if len(v) > 1)
    )
    line(
        "players whose position changed",
        sum(1 for v in positions.values() if len(v) > 1),
    )

    print("\n## Vocabularies")
    for field in ("position", "practice", "game_status"):
        counts = collections.Counter(r[field] for r in rows)
        line(f"{field} distinct values", len(counts))
        for value, count in counts.most_common():
            print(f"    {count:5d}  {value or '(empty)'}")
    line("injury text distinct values", len({r["injury"] for r in rows}))

    print("\n## Fantasy coverage")
    fantasy = sum(1 for r in rows if r["position"] in FANTASY_POSITIONS)
    line(
        "rows at QB/RB/WR/TE/K",
        f"{fantasy} of {len(rows)} ({100 * fantasy / len(rows):.1f}%)",
    )

    print("\n## Partial rows")
    line("no practice status", sum(1 for r in rows if not r["practice"]))
    line(
        "no practice status but a game status",
        sum(1 for r in rows if not r["practice"] and r["game_status"]),
    )
    line(
        "all three data cells blank",
        sum(1 for r in rows if not any((r["injury"], r["practice"], r["game_status"]))),
    )


def probe(season, week):
    """Print the caching headers, and whether If-Modified-Since is honored."""
    request = weekly_request(season, week)
    with urllib.request.urlopen(request, timeout=60) as response:
        headers = {k.lower(): v for k, v in response.headers.items()}
        size = len(response.read())
    print(f"{request.full_url}\n  status {response.status}, {size} bytes")
    for header in ("cache-control", "etag", "last-modified", "vary", "x-nfl-geo"):
        print(f"  {header}: {headers.get(header, '(absent)')}")
    request.add_header("If-Modified-Since", "Mon, 01 Sep 2025 00:00:00 GMT")
    try:
        with urllib.request.urlopen(request, timeout=60) as response:
            status, length = response.status, len(response.read())
    except urllib.error.HTTPError as refused:
        status, length = refused.code, len(refused.read())
    print(f"  If-Modified-Since replied {status} with {length} bytes")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--season", type=int, default=2025)
    parser.add_argument("--weeks", default="1-18", help="e.g. 1-18 or 1,2,3")
    parser.add_argument("--refresh", action="store_true", help="re-fetch cached pages")
    parser.add_argument(
        "--probe", action="store_true", help="report the access surface only"
    )
    parser.add_argument("--json", help="write parsed rows here")
    args = parser.parse_args()

    if "-" in args.weeks:
        low, high = args.weeks.split("-")
        weeks = list(range(int(low), int(high) + 1))
    else:
        weeks = [int(w) for w in args.weeks.split(",")]

    if args.probe:
        probe(args.season, weeks[0])
        return

    rows, pages = [], {}
    for week in weeks:
        pages[week] = parse(fetch(args.season, week, args.refresh), week)
        if pages[week]:
            rows.extend(pages[week]["rows"])

    report(rows, pages)
    if args.json:
        with open(args.json, "w") as out:
            json.dump(rows, out, indent=2)


if __name__ == "__main__":
    main()
