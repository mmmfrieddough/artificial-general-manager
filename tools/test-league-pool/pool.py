#!/usr/bin/env python3
"""Hand each checkout a test league of its own from a pool, and add to the pool.

The pool is a directory: a file per league, named by its number and holding its
ESPN league id, and beside it, while a checkout holds that league, a `.claim`
file naming the checkout. A claim lasts as long as its checkout's directory
does, so removing a worktree releases its league. Run it from inside the
checkout the claim is for.
"""

# Deferred annotations let the stock python3 on macOS, which is 3.9, run this.
from __future__ import annotations

import argparse
import fcntl
import json
import os
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

GAME = "apis/v3/games/ffl"
READS = f"https://lm-api-reads.fantasy.espn.com/{GAME}"
WRITES = f"https://lm-api-writes.fantasy.espn.com/{GAME}"
NAME = "AGM Test League {}"

# ESPN takes a draft time only on a quarter hour.
QUARTER_HOUR = 15 * 60
SCHEDULE_LEAD = 15 * 60

ATTEMPTS = 5


def pool_dir() -> Path:
    config = os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config"
    return Path(config) / "agm" / "test-leagues"


def pool() -> dict[int, str]:
    """Each league's number and ESPN id, in order. A number reserved by a
    creation still under way has no id yet and is left out."""
    leagues = {
        int(entry.name): entry.read_text().strip()
        for entry in pool_dir().glob("*")
        if entry.name.isdigit()
    }
    return {number: league for number, league in sorted(leagues.items()) if league}


@contextmanager
def locked() -> Iterator[None]:
    """Held while a change to the pool is decided, so two checkouts never act on
    one reading of it."""
    pool_dir().mkdir(parents=True, exist_ok=True)
    with (pool_dir() / ".lock").open("w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        yield


def claim_path(number: int) -> Path:
    return pool_dir() / f"{number}.claim"


def holder(number: int) -> str | None:
    """The checkout holding this league, while that checkout still exists."""
    try:
        checkout = claim_path(number).read_text().strip()
    except FileNotFoundError:
        return None
    return checkout if Path(checkout).is_dir() else None


def held_by(checkout: str) -> int | None:
    return next((number for number in pool() if holder(number) == checkout), None)


def take(number: int, checkout: str) -> bool:
    """Claim a league for `checkout` unless a checkout that still exists holds it."""
    if holder(number) is not None:
        return False
    written = claim_path(number).with_suffix(".writing")
    written.write_text(checkout + "\n")
    written.replace(claim_path(number))
    return True


def checkout_of(directory: str) -> str | None:
    """The checkout a claim belongs to: the git work tree holding `directory`."""
    found = subprocess.run(
        ["git", "-C", directory, "rev-parse", "--show-toplevel"],
        capture_output=True,
        text=True,
        check=False,
    )
    return str(Path(found.stdout.strip()).resolve()) if found.returncode == 0 else None


def claim(checkout: str, wanted: int | None) -> None:
    leagues = pool()
    if not leagues:
        sys.exit(
            f"no test leagues in {pool_dir()}; CONTRIBUTING.md says how to create them"
        )
    held = held_by(checkout)
    if wanted is None:
        if held is None:
            held = next((number for number in leagues if take(number, checkout)), None)
        if held is None:
            sys.exit(
                f"all {len(leagues)} test leagues are held; `just league` lists them"
            )
        print(leagues[held])
        return
    if wanted not in leagues:
        sys.exit(f"the pool has no test league {wanted}; `just league` lists them")
    if held != wanted:
        if not take(wanted, checkout):
            sys.exit(f"test league {wanted} is held by {holder(wanted)}")
        if held is not None:
            claim_path(held).unlink()
    print(leagues[wanted])


def release(checkout: str) -> None:
    held = held_by(checkout)
    if held is not None:
        claim_path(held).unlink()
        print(f"released test league {held}")


def status(checkout: str | None) -> None:
    for number, league in pool().items():
        current = holder(number)
        if current is None:
            note = "free"
        elif current == checkout:
            note = "held by this checkout"
        else:
            note = f"held by {current}"
        print(f"{NAME.format(number)}  {league}  {note}")


def request(role: str, method: str, url: str, body: object = None) -> Any:
    swid = os.environ[f"AGM_TEST_{role}_SWID"]
    espn_s2 = os.environ[f"AGM_TEST_{role}_ESPN_S2"]
    headers = {
        "Accept": "application/json",
        "Cookie": f"SWID={swid}; espn_s2={espn_s2}",
        "X-Fantasy-Source": "kona",
        "X-Fantasy-Platform": "espn-fantasy-web",
    }
    data = None
    if body is not None:
        data = json.dumps(body).encode()
        headers["Content-Type"] = "application/json"
    sent = urllib.request.Request(url, data=data, headers=headers, method=method)
    attempt = 1
    while True:
        try:
            with urllib.request.urlopen(sent, timeout=30) as response:
                raw = response.read()
            return json.loads(raw) if raw else None
        except urllib.error.HTTPError as error:
            refusal = error.read()
            # A settings write straight after the joins can meet the league
            # still taking them in, and is accepted once it has.
            if b"SETTINGS_UPDATE_CONFLICT" not in refusal or attempt == ATTEMPTS:
                sys.exit(
                    f"{method} {url.split('?')[0]}: {error.code} {refusal[:500]!r}"
                )
        attempt += 1
        time.sleep(3)


def fill_and_schedule(created: Any, reads: str, writes: str, size: int) -> int:
    """Fill a new league's teams and schedule its autopick draft, returning its
    start in Unix seconds."""
    league = created["id"]
    invite = next(
        invite["id"]
        for invite in created["invited"]
        if invite["inviteType"] == "COPY_TO_CLIPBOARD" and not invite["isDeleted"]
    )
    # The commissioner already holds a team and the manager takes one, as an
    # installation's owner would; the third account takes the rest, which ESPN
    # allows from a single invitation.
    for role in ["MANAGER"] + ["THIRD"] * (size - 2):
        # ESPN refuses the SWID's braces unencoded, with an empty 400.
        member = urllib.parse.quote(os.environ[f"AGM_TEST_{role}_SWID"], safe="")
        request(
            role,
            "POST",
            f"{writes}/{league}/invites/{invite}?memberId={member}&join=true",
            {"id": invite, "teamId": -1},
        )
    lead = int(time.time()) + SCHEDULE_LEAD
    draft = (lead // QUARTER_HOUR + 1) * QUARTER_HOUR
    request(
        "COMMISSIONER",
        "POST",
        f"{writes}/{league}/settings",
        {"draftSettings": {"type": "AUTOPICK", "date": draft * 1000}},
    )
    # ESPN can accept a time while keeping a schedule it already had, so the
    # time returned is the one read back.
    read = request("COMMISSIONER", "GET", f"{reads}/{league}?view=mSettings")
    settings = read["settings"]["draftSettings"]
    if not read["status"]["isFull"]:
        sys.exit("not every team in the new league filled")
    if settings.get("type") != "AUTOPICK" or settings.get("date") is None:
        sys.exit("ESPN holds no autopick draft schedule for the new league")
    return int(settings["date"]) // 1000


def create(size: int) -> None:
    """Create the next league in the pool, fill every team, and schedule its draft."""
    with locked():
        number = (
            max(
                (
                    int(entry.name)
                    for entry in pool_dir().glob("*")
                    if entry.name.isdigit()
                ),
                default=0,
            )
            + 1
        )
        entry = pool_dir() / str(number)
        entry.touch()
        claim_path(number).unlink(missing_ok=True)
    league = None
    try:
        game = request("COMMISSIONER", "GET", READS)
        leagues = f"seasons/{game['currentSeasonId']}/segments/0/leagues"
        reads, writes = f"{READS}/{leagues}", f"{WRITES}/{leagues}"
        created = request(
            "COMMISSIONER",
            "POST",
            f"{writes}?createAsTypeId=1",
            {
                "members": [
                    {
                        "id": os.environ["AGM_TEST_COMMISSIONER_SWID"],
                        "isLeagueCreator": True,
                    }
                ],
                "settings": {
                    "isCustomizable": True,
                    "name": NAME.format(number),
                    "size": str(size),
                },
            },
        )
        league = str(created["id"])
        scheduled = fill_and_schedule(created, reads, writes, size)
    except BaseException:
        entry.unlink()
        if league is not None:
            # Left in place it would hold the next league's name outside the pool.
            request("COMMISSIONER", "DELETE", f"{writes}/{league}")
        raise
    entry.write_text(league + "\n")
    at = time.strftime("%I:%M %p %Z", time.localtime(scheduled))
    print(f"added {NAME.format(number)}, {league}, which drafts itself at {at}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command")
    claiming = commands.add_parser(
        "claim", help="print this checkout's league id, claiming one if it holds none"
    )
    claiming.add_argument("number", nargs="?", type=int, help="the league wanted")
    commands.add_parser("release", help="give this checkout's league back")
    commands.add_parser("status", help="list the pool and who holds each league")
    creating = commands.add_parser("create", help="add a league to the pool")
    creating.add_argument("size", nargs="?", type=int, default=4, help="its team count")
    arguments = parser.parse_args()
    if arguments.command == "create":
        create(arguments.size)
        return
    checkout = checkout_of(os.getcwd())
    if arguments.command in (None, "status"):
        status(checkout)
        return
    if checkout is None:
        sys.exit(
            f"{os.getcwd()} is in no git checkout; a test league is claimed for "
            "a checkout and released when it is removed"
        )
    with locked():
        if arguments.command == "claim":
            claim(checkout, arguments.number)
        else:
            release(checkout)


if __name__ == "__main__":
    main()
