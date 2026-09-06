#!/usr/bin/env python3
"""Compose the deployment's health from what it left behind by operating, and
push it to the external check.
"""

import argparse
import http.client
import json
import os
import sqlite3
import subprocess
import sys
import time
import urllib.error
import urllib.request
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from fantasy_events import POLL_INTERVAL
from fantasy_state import (
    bound_league,
    credentials_path,
    observations_path,
    profile_path,
    state_path,
)

DISK_ALARM = 0.90
"""Fraction of the filesystem in use past which the owner is paged."""

STALE_AFTER = 6 * POLL_INTERVAL
"""Seconds without a successful ESPN read past which a bound installation is
failing to work: six polls lost in a row rather than one slow one."""

LOOPING_RESTARTS = 3
RECENT_RESTART = 600.0
"""A unit restarted this many times whose latest start is this recent is
crash-looping. The start limit does not catch one that runs for more than a
moment before dying, and it reads as active or activating on every sample."""

RUNNING = frozenset({"active", "activating", "reloading", "deactivating"})
"""Unit states that are not a failure. The two transitions are what a restart
looks like for a few seconds, and a deploy restarts the gateway."""

PING_URL_VARIABLE = "HEALTHCHECKS_PING_URL"
PING_TIMEOUT = 10.0


@dataclass(frozen=True)
class Unit:
    name: str
    active: str
    sub: str
    restarts: int
    active_for: float | None


@dataclass(frozen=True)
class Disk:
    used: int
    available: int

    @property
    def fraction(self) -> float:
        total = self.used + self.available
        return self.used / total if total else 0.0


@dataclass(frozen=True)
class Espn:
    """`bound_at` is when the league was bound with a credential pair, and
    `None` where it is not. The pair itself is never opened: its presence is
    the only fact needed here. `unreadable` is why the reads could not be
    read, which is the collector's failure rather than ESPN's."""

    detail: str
    bound_at: float | None
    reads: dict[str, float]
    unreadable: str | None = None


@dataclass(frozen=True)
class Facts:
    collected_at: float
    uptime: float
    disk: Disk
    files: dict[str, int | None]
    units: tuple[Unit, ...]
    espn: Espn
    last_turn: float | None


class PingFailed(Exception):
    """The push did not arrive. Never carries the URL."""


def read_units(names: Sequence[str]) -> tuple[Unit, ...]:
    """One `systemctl show` for all of them, which answers in the order asked."""
    if not names:
        return ()
    output = subprocess.run(
        [
            "systemctl",
            "show",
            "--property=ActiveState,SubState,NRestarts,ActiveEnterTimestampMonotonic",
            *names,
        ],
        check=True,
        capture_output=True,
        text=True,
    ).stdout
    now = time.clock_gettime(time.CLOCK_MONOTONIC)
    units = []
    for name, block in zip(names, output.strip().split("\n\n"), strict=True):
        properties = dict(
            line.split("=", 1) for line in block.splitlines() if "=" in line
        )
        # Microseconds on the same monotonic clock, and zero for a unit that
        # has never been active.
        entered = int(properties.get("ActiveEnterTimestampMonotonic") or 0)
        units.append(
            Unit(
                name=name,
                active=properties.get("ActiveState", "unknown"),
                sub=properties.get("SubState", "unknown"),
                restarts=int(properties.get("NRestarts") or 0),
                active_for=now - entered / 1_000_000 if entered else None,
            )
        )
    return tuple(units)


def read_disk(path: Path) -> Disk:
    usage = os.statvfs(path)
    # `df`'s figures: what is used against what an unprivileged writer may
    # still take, leaving the root-reserved blocks out of both.
    return Disk(
        used=(usage.f_blocks - usage.f_bfree) * usage.f_frsize,
        available=usage.f_bavail * usage.f_frsize,
    )


def read_file_sizes() -> dict[str, int | None]:
    """Each state file with its write-ahead log, which holds what has not yet
    been folded in and can be the larger of the two."""
    sizes: dict[str, int | None] = {}
    for path in (state_path(), observations_path()):
        if not path.is_file():
            sizes[path.name] = None
            continue
        total = path.stat().st_size
        log = path.with_name(f"{path.name}-wal")
        if log.is_file():
            total += log.stat().st_size
        sizes[path.name] = total
    return sizes


def read_espn() -> Espn:
    if bound_league() is None:
        return Espn("no league bound", None, {})
    try:
        if credentials_path().stat().st_size == 0:
            raise OSError
    except OSError:
        return Espn("no credential pair", None, {})
    # The profile's own modification time is when the league was bound, so a
    # freshly bound installation is not stale before its first poll is due.
    bound_at = profile_path().stat().st_mtime
    try:
        return Espn("bound", bound_at, read_last_reads(state_path()))
    except sqlite3.Error as failure:
        return Espn("bound", bound_at, {}, unreadable=str(failure))


def read_last_reads(path: Path) -> dict[str, float]:
    """When each dataset was last read from ESPN and accepted, whether as a new
    document or as one ESPN confirmed still stands. Both stamp the row."""
    if not path.is_file():
        return {}
    connection = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    try:
        connection.execute("PRAGMA busy_timeout = 5000")
        rows = connection.execute(
            "SELECT dataset, MAX(retrieved_at) FROM cached_reads GROUP BY dataset"
        ).fetchall()
    finally:
        connection.close()
    return {str(dataset): float(at) for dataset, at in rows}


def read_last_turn(state_dir: Path, agent: str) -> float | None:
    """The last completed run that counted as activity, from the index the
    runtime keeps of its sessions. Dashboard information only: turns have no
    promised cadence, so this never becomes an alarm."""
    index = state_dir / "agents" / agent / "sessions" / "sessions.json"
    try:
        sessions = json.loads(index.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    stamps = [
        entry["lastActivityAt"]
        for entry in sessions.values()
        if isinstance(entry, dict)
        and isinstance(entry.get("lastActivityAt"), int | float)
    ]
    return max(stamps) / 1000.0 if stamps else None


def collect(*, state_dir: Path, agent: str, units: Sequence[str], disk: Path) -> Facts:
    return Facts(
        collected_at=time.time(),
        uptime=time.clock_gettime(
            getattr(time, "CLOCK_BOOTTIME", time.CLOCK_MONOTONIC)
        ),
        disk=read_disk(disk),
        files=read_file_sizes(),
        units=read_units(units),
        espn=read_espn(),
        last_turn=read_last_turn(state_dir, agent),
    )


def failures(facts: Facts) -> list[str]:
    """Every way the system is failing to work, each with what the owner does
    about it. Nothing here keys on the league being quiet."""
    reasons = []
    for unit in facts.units:
        if unit.active not in RUNNING:
            reasons.append(
                f"{unit.name} is {unit.active} ({unit.sub}): read its journal"
                f" on the host with journalctl -u {unit.name}, then restart it"
                " or redeploy"
            )
        elif (
            unit.restarts >= LOOPING_RESTARTS
            and unit.active_for is not None
            and unit.active_for < RECENT_RESTART
        ):
            reasons.append(
                f"{unit.name} has restarted {unit.restarts} times, the last"
                f" {_duration(unit.active_for)} ago: read its journal on the"
                f" host with journalctl -u {unit.name}, then redeploy"
            )
    if facts.disk.fraction >= DISK_ALARM:
        reasons.append(
            f"disk is {_percent(facts.disk.fraction)} used, past"
            f" {_percent(DISK_ALARM)}: free space on the host, or resize it"
        )
    espn = facts.espn
    if espn.unreadable is not None:
        reasons.append(
            f"the collector could not read {state_path().name}"
            f" ({espn.unreadable}): read its journal on the host with"
            " journalctl -u agm-health.service, then redeploy"
        )
    elif espn.bound_at is not None:
        age = facts.collected_at - max([espn.bound_at, *espn.reads.values()])
        if age > STALE_AFTER:
            reasons.append(
                f"no ESPN read has succeeded in {_duration(age)}: check"
                " fantasy-events on the host, and if ESPN refuses the credential"
                " pair, hand the assistant fresh cookies through owner_setup"
            )
    return reasons


def render(facts: Facts, reasons: Sequence[str]) -> str:
    """The compact status the dashboard shows. Facts only: no credential, no
    session, and nothing that names the league or the owner."""
    lines = [f"status: {'failing' if reasons else 'ok'}"]
    lines.extend(f"- {reason}" for reason in reasons)
    lines.append(f"host: up {_duration(facts.uptime)}")
    lines.append(
        f"disk: {_percent(facts.disk.fraction)} used,"
        f" {_size(facts.disk.available)} free"
    )
    lines.append(
        "state: "
        + ", ".join(
            f"{name} {'absent' if size is None else _size(size)}"
            for name, size in facts.files.items()
        )
    )
    for unit in facts.units:
        lines.append(
            f"unit {unit.name}: {unit.active} ({unit.sub}), {unit.restarts} restarts"
        )
    lines.append(_espn_line(facts))
    if facts.last_turn is None:
        lines.append("agent: no turn recorded")
    else:
        lines.append(
            f"agent: last turn {_duration(facts.collected_at - facts.last_turn)} ago"
        )
    stamp = datetime.fromtimestamp(facts.collected_at, UTC)
    lines.append(f"collected: {stamp.strftime('%Y-%m-%dT%H:%M:%SZ')}")
    return "\n".join(lines) + "\n"


def _espn_line(facts: Facts) -> str:
    espn = facts.espn
    if espn.bound_at is None:
        return f"espn: not configured ({espn.detail})"
    if espn.unreadable is not None:
        return "espn: bound, reads unreadable"
    if not espn.reads:
        return "espn: bound, no read yet"
    newest = max(espn.reads.values())
    datasets = ", ".join(
        f"{dataset} {_duration(facts.collected_at - at)}"
        for dataset, at in sorted(espn.reads.items())
    )
    return (
        f"espn: bound, last read {_duration(facts.collected_at - newest)} ago;"
        f" {datasets}"
    )


def push(url: str, *, ok: bool, body: str) -> None:
    """Success to the check's own URL, failure to its `/fail`, the body with
    both. One attempt: a lost push is what the check's grace is for."""
    target = url.rstrip("/") + ("" if ok else "/fail")
    try:
        request = urllib.request.Request(
            target,
            data=body.encode("utf-8"),
            method="POST",
            headers={
                "Content-Type": "text/plain; charset=utf-8",
                "User-Agent": "agm-health-collector",
            },
        )
        with urllib.request.urlopen(request, timeout=PING_TIMEOUT) as response:
            response.read()
    except urllib.error.HTTPError as refused:
        raise PingFailed(
            f"the check answered {refused.code} {refused.reason}"
        ) from None
    except (
        urllib.error.URLError,
        OSError,
        ValueError,
        http.client.HTTPException,
    ) as bad:
        # The reason where there is one, never the exception's own text, which
        # can repeat the URL.
        reason = getattr(bad, "reason", type(bad).__name__)
        raise PingFailed(f"the check could not be reached: {reason}") from None


def _percent(fraction: float) -> str:
    return f"{round(fraction * 100)}%"


def _size(size: int) -> str:
    value = float(size)
    if value < 1000:
        return f"{value:.0f}B"
    for suffix in ("K", "M", "G"):
        value /= 1024
        if value < 1000:
            return f"{value:.1f}{suffix}"
    return f"{value / 1024:.1f}T"


def _duration(seconds: float) -> str:
    seconds = max(0.0, seconds)
    days, remainder = divmod(int(seconds), 86400)
    hours, remainder = divmod(remainder, 3600)
    minutes, secs = divmod(remainder, 60)
    if days:
        return f"{days}d {hours}h"
    if hours:
        return f"{hours}h {minutes}m"
    if minutes:
        return f"{minutes}m"
    return f"{secs}s"


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--state-dir",
        type=Path,
        required=True,
        help="the runtime's state directory, where its session index sits",
    )
    parser.add_argument("--agent", default="main")
    parser.add_argument(
        "--unit",
        action="append",
        default=[],
        help="a systemd unit that must be running; may be repeated",
    )
    parser.add_argument("--disk", type=Path, default=Path("/"))
    parser.add_argument(
        "--no-ping", action="store_true", help="print the status and push nothing"
    )
    args = parser.parse_args(argv)

    facts = collect(
        state_dir=args.state_dir, agent=args.agent, units=args.unit, disk=args.disk
    )
    reasons = failures(facts)
    body = render(facts, reasons)
    print(body, end="")

    if args.no_ping:
        return 0
    url = os.environ.get(PING_URL_VARIABLE)
    if not url:
        print(
            f"{PING_URL_VARIABLE} is not set, so nothing was pushed.", file=sys.stderr
        )
        return 2
    try:
        push(url, ok=not reasons, body=body)
    except PingFailed as failure:
        print(f"the push did not arrive: {failure}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
