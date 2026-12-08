"""Game-day inactive articles, hand-written from a real one.

Reduced to the markup the parser keys on: the pair of club logos that name a
game's clubs, the game's own address that scopes it, a heading per club, and a
list item per player. The unrelated fixture strip every page carries is included
because excluding it is the parser's job.
"""

Club = tuple[str, str]
"""A club as the article names it twice: abbreviation, then nickname."""


def game(away: Club, home: Club, season: int, week: int, *clubs: str) -> str:
    """One game unit: two logos, the address that scopes it, then its clubs."""
    return (
        f'<img data-src="https://static.www.nfl.com/f_auto/league/api/clubs/logos/{away[0]}">'
        f'<a href="/teams/{away[1]}">{away[1]}</a>'
        f'<img data-src="https://static.www.nfl.com/f_auto/league/api/clubs/logos/{home[0]}">'
        f'<a href="https://www.nfl.com/games/{away[1]}-at-{home[1]}-{season}-reg-{week}">'
        "1:00 p.m. ET</a>"
        "<ul><li><strong>WHERE: </strong>A Stadium (A City)</li>"
        "<li><strong>WHEN:</strong> 1:00 p.m. ET | FOX</li></ul>" + "".join(clubs)
    )


def club(nickname: str, *players: str) -> str:
    items = "".join(f"<li>{one}</li>" for one in players)
    return f"<h3>{nickname.upper()}</h3><ul>{items}</ul>"


STRIP = (
    '<img data-src="https://static.www.nfl.com/f_auto/league/api/clubs/logos/BUF">'
    '<img data-src="https://static.www.nfl.com/f_auto/league/api/clubs/logos/NYJ">'
    '<a href="/games/bills-at-jets-2026-reg-3">SUN 1:00PM</a>'
)
"""The fixture strip at the top of every page. Its addresses are shaped like the
article's own and no heading beneath it names a club, which is what excludes
it."""

PUBLISHED = (
    STRIP
    + "<h2>EARLY WINDOW</h2>"
    + game(
        ("TEN", "titans"),
        ("JAX", "jaguars"),
        2025,
        18,
        club("titans", "S Amani Hooker", "LB Arden Key"),
        club("jaguars", "CB Keith Taylor"),
    )
    + game(
        ("AZ", "cardinals"),
        ("LA", "rams"),
        2025,
        18,
        club("cardinals", "WR Marvin Harrison Jr."),
        club("rams", "QB Stetson Bennett"),
    )
)

PAGE_AFTER_ARTICLE = (
    PUBLISHED + "<ul><li>NEWS Week 18 injuries to monitor</li><li>NFL Shop</li></ul>"
)

ONE_ITEM_PER_CLUB = STRIP + game(
    ("TEN", "titans"),
    ("JAX", "jaguars"),
    2025,
    18,
    club("titans", "S Amani Hooker<br/> LB Arden Key<br/>"),
)

NOBODY_LISTED = STRIP + game(
    ("TEN", "titans"),
    ("JAX", "jaguars"),
    2025,
    18,
    club("titans"),
    club("jaguars"),
)
"""Both clubs rendering their heading with an empty list, which is what the
article looks like before the clubs have filed."""

NOT_AN_ARTICLE = STRIP + "<h2>Standings</h2><ul><li>Buffalo Bills</li></ul>"

STRAY_HEADING = STRIP + game(
    ("TEN", "titans"),
    ("JAX", "jaguars"),
    2025,
    18,
    club("titans", "S Amani Hooker"),
    club("related content", "WR Somebody Else"),
    club("jaguars", "CB Keith Taylor"),
)
"""A heading between two clubs naming neither, which must not carry the players
under it into the club above."""


def earlier_game_in_header(earlier: str) -> str:
    """A header whose venue links an earlier game, ahead of the address of the
    game the article lists."""
    return (
        STRIP
        + '<img data-src="https://static.www.nfl.com/f_auto/league/api/clubs/logos/DAL">'
        + '<img data-src="https://static.www.nfl.com/f_auto/league/api/clubs/logos/SEA">'
        + "<ul><li><strong>WHERE: </strong>"
        + f'<a href="https://www.nfl.com/games/{earlier}">Lumen Field (Seattle)</a>'
        + "</li><li><strong>WHEN: </strong>"
        + '<a href="https://www.nfl.com/games/cowboys-at-seahawks-2026-reg-13?tab=overview">'
        + "8:15 p.m. ET | ABC, ESPN, NFL+</a></li></ul>"
        + club("<strong>cowboys</strong>", "WR/KR KaVontae Turpin", "TE Jake Ferguson")
        + club("<strong>seahawks</strong>", "RB Jadarian Price")
    )


LATER_WEEK = STRIP + game(
    ("DAL", "cowboys"),
    ("NYG", "giants"),
    2026,
    1,
    club("cowboys", "WR CeeDee Lamb"),
)

INDEX = """<?xml version="1.0" encoding="UTF-8"?>
<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
 <url><loc>https://www.nfl.com/news/nfl-week-1-inactives-players-ruled-out-for-sunday-s-13-games</loc>
  <lastmod>2026-09-13T15:30:00Z</lastmod></url>
 <url><loc>https://www.nfl.com/news/a-club-signs-a-quarterback</loc>
  <lastmod>2026-09-13T16:00:00Z</lastmod></url>
 <url><loc>https://www.nfl.com/news/chiefs-vs-chargers-week-1-inactives-players-ruled-out-for-thursday-s-game</loc>
  <lastmod>2026-09-10T22:45:00Z</lastmod></url>
</urlset>
"""

MALFORMED_INDEX = "<urlset><url><loc>unterminated"
