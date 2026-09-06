#!/usr/bin/env python3
"""Compose the deployment's health from what it left behind by operating, and
push it to the external check.

Nothing here asks a service how it is. A failing one cannot be asked, and a
probe sent to ESPN would spend the request budget on a question the last real
read already answered. Every fact comes from systemd, the filesystem, the
shared read cache, or the runtime's own session index.
"""

import argparse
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

DISK_ALARM = 0.90
"""Fraction of the filesystem in use past which the owner is paged. The session
store and the journal are each capped, so reaching this means something outside
those budgets is growing."""

STALE_AFTER = 30 * 60.0
"""Seconds without a successful ESPN read past which a bound installation is
failing to work. The events service reads the league every five minutes, so
this is six polls lost in a row rather than one slow one."""

RUNNING = frozenset({"active", "activating", "reloading"})
"""Unit states that are not a failure. `activating` covers the seconds a
restart takes and a boot still under way, which would otherwise page the owner
on every deploy."""

PING_URL_VARIABLE = "HEALTHCHECKS_PING_URL"
PING_TIMEOUT = 10.0
PING_ATTEMPTS = 3
PING_RETRY = 2.0

STATE_FILES = ("state.sqlite3", "observations.sqlite3")


@dataclass(frozen=True)
class Unit:
    name: str
    load: str
    active: str
    sub: str
    restarts: int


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
    """Whether a league is bound with a credential pair, and when each dataset
    was last read for real. The pair itself is never opened: its presence is
    the only fact needed here."""

    configured: bool
    detail: str
    bound_at: float | None
    reads: dict[str, float]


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
    """Every attempt to reach the check failed. Never carries the URL."""


def read_units(names: Sequence[str]) -> tuple[Unit, ...]:
    """One `systemctl show` for all of them, which answers in the order asked
    and describes an unknown unit as one that is not found."""
    if not names:
        return ()
    output = subprocess.run(
        [
            "systemctl",
            "show",
            "--property=LoadState,ActiveState,SubState,NRestarts",
            *names,
        ],
        check=True,
        capture_output=True,
        text=True,
    ).stdout
    units = []
    for name, block in zip(names, output.strip().split("\n\n"), strict=True):
        properties = dict(
            line.split("=", 1) for line in block.splitlines() if "=" in line
        )
        units.append(
            Unit(
                name=name,
                load=properties.get("LoadState", "unknown"),
                active=properties.get("ActiveState", "unknown"),
                sub=properties.get("SubState", "unknown"),
                restarts=int(properties.get("NRestarts") or 0),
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


def read_file_sizes(agm_state: Path) -> dict[str, int | None]:
    """Each state file with its write-ahead log, which holds what has not yet
    been folded in and can be the larger of the two."""
    sizes: dict[str, int | None] = {}
    for name in STATE_FILES:
        base = agm_state / name
        if not base.is_file():
            sizes[name] = None
            continue
        total = base.stat().st_size
        log = agm_state / f"{name}-wal"
        if log.is_file():
            total += log.stat().st_size
        sizes[name] = total
    return sizes


def read_espn(agm_state: Path) -> Espn:
    profile = agm_state / "espn-profile.json"
    credentials = agm_state / "espn-credentials.json"
    try:
        payload = json.loads(profile.read_text(encoding="utf-8"))
        bound = all(field in payload for field in ("season", "league_id", "team_id"))
    except (OSError, ValueError, TypeError):
        bound = False
    if not bound:
        return Espn(False, "no league bound", None, {})
    try:
        if credentials.stat().st_size == 0:
            raise OSError
    except OSError:
        return Espn(False, "no credential pair", None, {})
    # The profile's own modification time is when the league was bound, so a
    # freshly bound installation is not stale before its first poll is due.
    return Espn(True, "bound", profile.stat().st_mtime, read_last_reads(agm_state))


def read_last_reads(agm_state: Path) -> dict[str, float]:
    """When each dataset was last read from ESPN and accepted, whether as a new
    document or as one ESPN confirmed still stands. Both stamp the row."""
    path = agm_state / "state.sqlite3"
    if not path.is_file():
        return {}
    connection = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    try:
        connection.execute("PRAGMA busy_timeout = 5000")
        rows = connection.execute(
            "SELECT dataset, MAX(retrieved_at) FROM cached_reads GROUP BY dataset"
        ).fetchall()
    except sqlite3.Error:
        # A file this reader does not know how to read reports no reads, and
        # a bound installation then goes stale, which is loud in the right
        # direction: the collector is behind the schema, not the other way.
        return {}
    finally:
        connection.close()
    return {str(dataset): float(at) for dataset, at in rows}


def read_last_turn(state_dir: Path, agent: str) -> float | None:
    """The newest activity in any of the agent's sessions, from the index the
    runtime keeps of them. Dashboard information only: turns have no promised
    cadence, so this never becomes an alarm."""
    index = state_dir / "agents" / agent / "sessions" / "sessions.json"
    try:
        sessions = json.loads(index.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    stamps = [
        entry["updatedAt"]
        for entry in sessions.values()
        if isinstance(entry, dict) and isinstance(entry.get("updatedAt"), int | float)
    ]
    return max(stamps) / 1000.0 if stamps else None


def read_uptime() -> float:
    clock = getattr(time, "CLOCK_BOOTTIME", time.CLOCK_MONOTONIC)
    return time.clock_gettime(clock)


def collect(
    *,
    state_dir: Path,
    agm_state: Path,
    agent: str,
    units: Sequence[str],
    disk: Path,
) -> Facts:
    return Facts(
        collected_at=time.time(),
        uptime=read_uptime(),
        disk=read_disk(disk),
        files=read_file_sizes(agm_state),
        units=read_units(units),
        espn=read_espn(agm_state),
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
    if facts.disk.fraction >= DISK_ALARM:
        reasons.append(
            f"disk is {_percent(facts.disk.fraction)} used, past"
            f" {_percent(DISK_ALARM)}: free space on the host, or resize it"
        )
    espn = facts.espn
    if espn.configured and espn.bound_at is not None:
        latest = max([espn.bound_at, *espn.reads.values()])
        age = facts.collected_at - latest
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
    if not espn.configured:
        return f"espn: not configured ({espn.detail})"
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
    both. Retried, because one lost request must not read as a dead host."""
    target = url.rstrip("/") + ("" if ok else "/fail")
    request = urllib.request.Request(
        target,
        data=body.encode("utf-8"),
        method="POST",
        headers={
            "Content-Type": "text/plain; charset=utf-8",
            "User-Agent": "agm-health-collector",
        },
    )
    failure = "no attempt was made"
    for attempt in range(PING_ATTEMPTS):
        if attempt:
            time.sleep(PING_RETRY)
        try:
            with urllib.request.urlopen(request, timeout=PING_TIMEOUT) as response:
                response.read()
            return
        except urllib.error.HTTPError as refused:
            failure = f"the check answered {refused.code} {refused.reason}"
        except (urllib.error.URLError, OSError) as unreachable:
            # The reason and not the exception itself, which repeats the URL.
            reason = getattr(unreachable, "reason", unreachable)
            failure = f"the check could not be reached: {reason}"
    raise PingFailed(failure)


def _percent(fraction: float) -> str:
    return f"{round(fraction * 100)}%"


def _size(size: int) -> str:
    value = float(size)
    for suffix in ("B", "K", "M", "G", "T"):
        if value < 1000 or suffix == "T":
            return f"{value:.0f}{suffix}" if suffix == "B" else f"{value:.1f}{suffix}"
        value /= 1024
    return f"{value:.1f}T"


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
    parser.add_argument("--state-dir", type=Path, required=True)
    parser.add_argument(
        "--agm-state",
        type=Path,
        required=True,
        help="where the ESPN profile, credential pair, and state files sit",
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
        "--no-ping",
        action="store_true",
        help="print the status and push nothing",
    )
    args = parser.parse_args(argv)

    facts = collect(
        state_dir=args.state_dir,
        agm_state=args.agm_state,
        agent=args.agent,
        units=args.unit,
        disk=args.disk,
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
