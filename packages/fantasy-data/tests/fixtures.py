"""Weekly injury report pages, hand-written from a real one.

Reduced to the markup the parser keys on: the header naming the season and
week, the report wrapper, a unit per game,
the matchup strip that names the game's two clubs, a sub-title per club, and a
five-column row per player.
"""

_ROW = (
    '<tr><td scope="row" tabindex="0"><a href="/players/{slug}/"'
    ' class="nfl-o-cta--link">{player}</a></td>'
    "<td>{position}</td><td>{injury}</td><td>{practice}</td><td>{game}</td></tr>"
)

_HEAD = (
    "<thead><tr><th>Player</th><th>Position</th><th>Injuries</th>"
    "<th>Practice Status</th><th>Game Status</th></tr></thead>"
)


def row(
    *, player: str, slug: str, position: str, injury: str, practice: str, game: str
) -> str:
    return _ROW.format(
        slug=slug,
        player=player,
        position=position,
        injury=injury,
        practice=practice,
        game=game,
    )


def club(name: str, *rows: str) -> str:
    """A club with a filing under its heading."""
    table = (
        '<table class="d3-o-table d3-o-table--detailed">'
        f"{_HEAD}<tbody>{''.join(rows)}</tbody></table>"
    )
    return awaited(name) + table


def awaited(name: str) -> str:
    """A club heading rendered with no table beneath it."""
    return f'<div class="d3-o-section-sub-title"><span>{name}</span></div>'


def strip(*clubs: tuple[str, str]) -> str:
    """The strip above a game, pairing each club's abbreviation with the
    nickname its heading below repeats. It renders whether or not either club
    has filed."""
    return (
        '<div class="nfl-c-matchup-strip">'
        + "".join(
            '<p class="nfl-c-matchup-strip__team-name">'
            f'<span class="nfl-c-matchup-strip__team-abbreviation"> {abbreviation} </span>'
            f'<a class="nfl-c-matchup-strip__team-fullname" href="/teams/{nickname}/">'
            f" {nickname} </a></p>"
            for abbreviation, nickname in clubs
        )
        + "</div>"
    )


def page(*units: str, season: int = 2026, week: int = 2) -> str:
    """The header names the week the page carries, which is not always the
    week its address asked for."""
    return (
        "<html><body>"
        f'<h1 class="nfl-c-content-header__title">{season} NFL Injury Report</h1>'
        f'<h2 class="nfl-c-content-header__roofline">Injuries - WEEK {week}</h2>'
        '<div class="nfl-o-injury-report__wrap">'
        '<h2 class="d3-o-section-title">SUNDAY, SEPTEMBER 13TH</h2>'
        + "".join(
            f'<section class="nfl-o-injury-report__unit">{unit}</section>'
            for unit in units
        )
        + "</div></body></html>"
    )


DIGGS = row(
    player="Trevon Diggs",
    slug="trevon-diggs",
    position="CB",
    injury="",
    practice="Full Participation in Practice",
    game="",
)

LAMB = row(
    player="CeeDee Lamb",
    slug="ceedee-lamb",
    position="WR",
    injury="Ankle",
    practice="Limited Participation in Practice",
    game="Questionable",
)

BROWN = row(
    player="A.J. Brown",
    slug="aj-brown",
    position="WR",
    injury="Not injury related - personal matter",
    practice="Did Not Participate In Practice",
    game="Out",
)

SMITH = row(
    player="DeVonta Smith",
    slug="devonta-smith",
    position="WR",
    injury="Knee",
    practice="",
    game="Doubtful",
)

HARRISON = row(
    player="Marvin Harrison Jr.",
    slug="marvin-harrison-jr",
    position="WR",
    injury="Concussion",
    practice="Did Not Participate In Practice",
    game="Out",
)

# Two in three rows are at positions no fantasy lineup starts, and some of
# those players share a name with one it does.
CHRIS_JONES = row(
    player="Chris Jones",
    slug="chris-jones",
    position="DT",
    injury="Calf",
    practice="Limited Participation in Practice",
    game="Questionable",
)

DALLAS_PHILADELPHIA = strip(("DAL", "Cowboys"), ("PHI", "Eagles"))
ARIZONA_KANSAS_CITY = strip(("AZ", "Cardinals"), ("KC", "Chiefs"))
"""The provider writes `AZ` where ESPN writes `ARI`."""

DALLAS_AT_PHILADELPHIA = (
    DALLAS_PHILADELPHIA + club("Cowboys", DIGGS, LAMB) + club("Eagles", BROWN, SMITH)
)

ARIZONA_AT_KANSAS_CITY = (
    ARIZONA_KANSAS_CITY + club("Cardinals", HARRISON) + club("Chiefs", CHRIS_JONES)
)

PUBLISHED = page(DALLAS_AT_PHILADELPHIA, ARIZONA_AT_KANSAS_CITY)

LAST_WEEK = page(DALLAS_AT_PHILADELPHIA, ARIZONA_AT_KANSAS_CITY, week=1)
"""What the address of a week not yet reached serves: the current week's page,
every club filed, under a header naming that week."""

PARTIALLY_PUBLISHED = page(
    DALLAS_PHILADELPHIA + awaited("Cowboys") + club("Eagles", BROWN, SMITH)
)

SCAFFOLD_ONLY = page(DALLAS_PHILADELPHIA + awaited("Cowboys") + awaited("Eagles"))

NOT_THE_REPORT = "<html><body><h1>Page not found</h1></body></html>"
