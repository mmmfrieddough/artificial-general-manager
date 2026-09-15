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
from typing import Any

from espn_fantasy.transport import CACHE_SOURCE
from fantasy_events import POLL_INTERVAL
from fantasy_state import (
    bound_league,
    credentials_path,
    observations_path,
    open_read_cache,
    profile_path,
    state_path,
)
from fantasy_state.store import open_database

AGENT = "main"

PROBE_SESSION = f"agent:{AGENT}:deploy-"
"""Prefix of the session keys the deploy's own context probe opens. Its turns
complete like any other, so counting them would let a deploy stand in for the
wake it restarted."""

DISK_ALARM = 0.90
"""Fraction of the filesystem in use past which the owner is paged."""

STALE_AFTER = 6 * POLL_INTERVAL
"""Seconds without a successful ESPN read past which a bound installation is
failing to work: six polls lost in a row rather than one slow one."""

TICK_GRACE = 3600.0
"""Seconds past the reconciliation cadence before a turn that should have run
counts as overdue. A turn takes minutes, and the floor below already absorbs a
gateway restart pushing the next one a full interval out. Every state only a
completed turn writes is measured against this same deadline."""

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
    `unbound` says why it is not. `unreadable` is the collector's own failure
    to read the reads, not ESPN's."""

    bound_at: float | None
    reads: dict[str, float]
    unbound: str | None = None
    unreadable: str | None = None


@dataclass(frozen=True)
class Credential:
    """The model credential in the runtime's own auth store: which provider it
    is for and when its access token expires.

    The runtime renews it and writes the renewal back to that store, so an
    expiry is a renewal deadline rather than a replacement deadline. Renewal is
    lazy, which is why an expiry a little way past means nothing on a host that
    has simply been quiet. `absent` says why there is no credential at all, and
    `unreadable` is the collector's own failure to look, which carries a
    different owner action because the credential may be perfectly good.

    A `provider` of `None` means the configuration names no model, so there is
    nothing to report on and nothing to alarm.

    Nothing here is secret. Only the provider name and the expiry are read, and
    the token material beside them in that store is never opened.
    """

    provider: str | None
    expires: float | None
    absent: str | None = None
    unreadable: str | None = None


@dataclass(frozen=True)
class Tick:
    """The reconciliation wake: how often it is configured to run, and when a
    turn last wrote to a session of this agent's that has completed one.

    The runtime records no last-run time for the wake itself, and `updatedAt`
    moves on a turn that failed before it reached the model, so that field
    alone says a turn was attempted rather than that one finished. A session
    carrying token counts has reached the model at least once, which is what
    makes its writes evidence.

    Any turn counts, not only the wake's. What is being asked is whether the
    runtime can still finish one, and an owner's turn answers that as well as a
    scheduled one does. The wake is what puts a floor under how long the
    question can go unanswered.
    """

    interval: float | None
    last_run: float | None


@dataclass(frozen=True)
class Facts:
    collected_at: float
    uptime: float
    disk: Disk
    files: dict[str, int | None]
    units: tuple[Unit, ...]
    espn: Espn
    credential: Credential
    last_activity: float | None
    tick: Tick
    gateway_unit: str | None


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
        return Espn(None, {}, unbound="no league bound")
    credentials = credentials_path()
    if not credentials.is_file() or credentials.stat().st_size == 0:
        return Espn(None, {}, unbound="no credential pair")
    # The profile's own modification time is when the league was bound, so a
    # freshly bound installation is not stale before its first poll is due.
    bound_at = profile_path().stat().st_mtime
    try:
        return Espn(bound_at, read_last_reads())
    except sqlite3.Error as failure:
        return Espn(bound_at, {}, unreadable=str(failure))


def read_last_reads() -> dict[str, float]:
    if not state_path().is_file():
        return {}
    cache = open_read_cache(state_path(), source=CACHE_SOURCE, readonly=True)
    try:
        return cache.last_retrieved()
    finally:
        cache.close()


def _named_sessions(state_dir: Path) -> list[tuple[str, dict[str, Any]]]:
    index = state_dir / "agents" / AGENT / "sessions" / "sessions.json"
    try:
        sessions = json.loads(index.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    return [(key, entry) for key, entry in sessions.items() if isinstance(entry, dict)]


def _newest(sessions: list[dict[str, Any]], field: str) -> float | None:
    stamps = [
        entry[field] for entry in sessions if isinstance(entry.get(field), int | float)
    ]
    return max(stamps) / 1000.0 if stamps else None


def read_last_activity(state_dir: Path, config: Path | None) -> float | None:
    """When a message last arrived on a channel for this agent to answer.

    Channel sessions only. The wake, the agent's own scheduled jobs, and the
    probe the deploy runs each write this field on sessions of their own, so
    counting those reports the deployment talking to itself as owner traffic
    and the line can never read older than one cadence. Never alarmed on:
    channel turns follow the owner and promise no cadence.
    """
    prefixes = tuple(f"agent:{AGENT}:{channel}:" for channel in read_channels(config))
    if not prefixes:
        return None
    arrived = [
        entry for key, entry in _named_sessions(state_dir) if key.startswith(prefixes)
    ]
    return _newest(arrived, "lastInteractionAt")


def _configured(config: Path | None) -> dict[str, Any]:
    """The configuration as a mapping, or an empty one where there is nothing
    readable there. A collector that raised on a malformed configuration would
    push nothing at all, which is worse than reporting less."""
    if config is None:
        return {}
    try:
        payload = json.loads(config.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return payload if isinstance(payload, dict) else {}


def read_channels(config: Path | None) -> tuple[str, ...]:
    """The channels the configuration enables, so the line above follows the
    configuration rather than a second list of channel names kept here."""
    channels = _configured(config).get("channels")
    if not isinstance(channels, dict):
        return ()
    return tuple(
        name
        for name, settings in channels.items()
        if isinstance(settings, dict) and settings.get("enabled")
    )


def read_tick(state_dir: Path, config: Path | None) -> Tick:
    # The deploy's probe is a completed turn that the wake did not run, so
    # counting it would reset this clock on every deploy.
    completed = [
        entry
        for key, entry in _named_sessions(state_dir)
        if not key.startswith(PROBE_SESSION) and _reached_the_model(entry)
    ]
    return Tick(
        interval=read_tick_interval(config),
        last_run=_newest(completed, "updatedAt"),
    )


def _reached_the_model(session: dict[str, Any]) -> bool:
    """Token counts are written from a model reply, so a session holding none
    has never had a turn get that far however recently it was written to."""
    total = session.get("totalTokens")
    return isinstance(total, int | float) and total > 0


def read_credential(state_dir: Path, config: Path | None) -> Credential:
    provider = read_model_provider(config)
    if provider is None:
        return Credential(None, None)
    store = state_dir / "agents" / AGENT / "agent" / "openclaw-agent.sqlite"
    if not store.is_file():
        return Credential(provider, None, absent="no auth store")
    try:
        expires = _stored_expiry(store, provider)
    except (sqlite3.Error, ValueError, TypeError) as failure:
        return Credential(provider, None, unreadable=str(failure))
    if expires is None:
        return Credential(provider, None, absent=f"no {provider} profile")
    return Credential(provider, expires)


def _stored_expiry(store: Path, provider: str) -> float | None:
    """The furthest access-token expiry across this provider's profiles.

    Read-only, because the gateway owns this file and writes to it whenever it
    renews. Through the project's own opener, which waits on a writer holding
    the file rather than reporting it busy; the runtime owns this schema, so
    there are no migrations of ours to hand it.
    """
    connection = open_database(store, (), readonly=True)
    try:
        rows = connection.execute(
            "select store_json from auth_profile_store"
        ).fetchall()
    finally:
        connection.close()
    expiries = []
    for (blob,) in rows:
        stored = json.loads(blob)
        if not isinstance(stored, dict):
            continue
        profiles = stored.get("profiles")
        if not isinstance(profiles, dict):
            continue
        for credential in profiles.values():
            if not isinstance(credential, dict):
                continue
            if credential.get("provider") != provider:
                continue
            expires = credential.get("expires")
            if isinstance(expires, int | float):
                expiries.append(expires / 1000.0)
    return max(expiries) if expiries else None


def read_model_provider(config: Path | None) -> str | None:
    """The provider half of the configured model, so the alarm and the runtime
    cannot disagree about which credential matters."""
    model = _agent_default(config, "model")
    if not isinstance(model, str):
        return None
    provider, _, _ = model.partition("/")
    return provider or None


def read_tick_interval(config: Path | None) -> float | None:
    """The configured wake cadence, from the file that configures it, so the
    alarm cannot be measuring against a second copy of the value."""
    heartbeat = _agent_default(config, "heartbeat")
    if not isinstance(heartbeat, dict):
        return None
    return _seconds(heartbeat.get("every"))


def _agent_default(config: Path | None, key: str) -> Any:
    defaults = _configured(config).get("agents", {})
    defaults = defaults.get("defaults") if isinstance(defaults, dict) else None
    return defaults.get(key) if isinstance(defaults, dict) else None


def _seconds(value: object) -> float | None:
    """A duration as the runtime takes it, where a bare number means minutes."""
    if isinstance(value, int | float):
        return float(value) * 60
    if not isinstance(value, str) or not value.strip():
        return None
    text = value.strip().lower()
    units = {"s": 1, "m": 60, "h": 3600, "d": 86400}
    scale = units.get(text[-1], 60)
    number = text[:-1] if text[-1] in units else text
    try:
        return float(number) * scale
    except ValueError:
        return None


def collect(
    *,
    state_dir: Path,
    units: Sequence[str],
    config: Path | None,
    gateway_unit: str | None,
) -> Facts:
    return Facts(
        collected_at=time.time(),
        uptime=time.clock_gettime(
            getattr(time, "CLOCK_BOOTTIME", time.CLOCK_MONOTONIC)
        ),
        disk=read_disk(Path("/")),
        files=read_file_sizes(),
        units=read_units(units),
        espn=read_espn(),
        credential=read_credential(state_dir, config),
        last_activity=read_last_activity(state_dir, config),
        tick=read_tick(state_dir, config),
        gateway_unit=gateway_unit,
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
    overdue = tick_overdue(facts)
    if overdue is not None:
        reasons.append(
            f"no reconciliation wake has run in {_duration(overdue)}: read the"
            " gateway's journal on the host with journalctl -u"
            f" {facts.gateway_unit}, then restart it or redeploy"
        )
    reasons.extend(credential_failures(facts))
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


def tick_overdue(facts: Facts) -> float | None:
    """How long the wake has been overdue, or `None` where it is not.

    Measured from the later of the last run and the gateway's own start: a
    gateway that has just come up owes nothing for a full interval, so a
    reboot and a deploy pass without paging the owner.
    """
    return _overdue_since(facts, facts.tick.last_run)


def _overdue_since(facts: Facts, *stamps: float | None) -> float | None:
    """How far past the wake deadline the latest of these stamps is.

    The deadline is one cadence and its grace, measured from the later of the
    stamps and the gateway's own start, because a restart pushes the next wake
    a full interval out. Given no stamp at all this answers how long a wake has
    been owed since the gateway came up, which is what a state only a turn
    writes is waiting on.
    """
    interval = facts.tick.interval
    if interval is None:
        return None
    candidates = [stamp for stamp in (*stamps, _gateway_started(facts)) if stamp]
    if not candidates:
        return None
    age = facts.collected_at - max(candidates)
    return age if age > interval + TICK_GRACE else None


def credential_failures(facts: Facts) -> list[str]:
    """Whether the agent still holds a model credential, and whether the
    runtime is still renewing it.

    Both states wait on the same deadline the wake does, because the runtime
    writes this store on a turn rather than on a clock. A host that has just
    come up has not owed one yet, whether the store is missing entirely or
    holds an expiry the next turn will renew. Where the gateway's start is not
    known, which is a run given no units rather than the timer's, nothing is
    owed and these report without alarming.
    """
    credential = facts.credential
    if credential.unreadable is not None:
        return [
            (
                "the collector could not read the auth store"
                f" ({credential.unreadable}): read its journal on the host with"
                " journalctl -u agm-health.service, then redeploy"
            )
        ]
    if credential.absent is not None:
        if _overdue_since(facts) is None:
            return []
        return [
            (
                f"the agent holds no model credential ({credential.absent}): the"
                " deploy seeds one, so redeploy, and if that leaves it absent"
                " replace CODEX_AUTH_JSON, delete the auth store, and deploy"
                " again"
            )
        ]
    if credential.expires is None or _overdue_since(facts, credential.expires) is None:
        return []
    stale = facts.collected_at - credential.expires
    return [
        (
            f"the model credential expired {_duration(stale)} ago and has not"
            " been renewed: read the gateway's journal on the host with"
            f" journalctl -u {facts.gateway_unit} for the refresh failure, then"
            " replace CODEX_AUTH_JSON, delete the auth store, and deploy again"
        )
    ]


def _gateway_started(facts: Facts) -> float | None:
    for unit in facts.units:
        if unit.name == facts.gateway_unit and unit.active_for is not None:
            return facts.collected_at - unit.active_for
    return None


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
    lines.append(_credential_line(facts))
    lines.append(_tick_line(facts))
    if facts.last_activity is None:
        lines.append("agent: nothing the owner has not seen")
    else:
        since = _duration(facts.collected_at - facts.last_activity)
        lines.append(f"agent: last owner or channel turn {since} ago")
    stamp = datetime.fromtimestamp(facts.collected_at, UTC)
    lines.append(f"collected: {stamp.strftime('%Y-%m-%dT%H:%M:%SZ')}")
    return "\n".join(lines) + "\n"


def _tick_line(facts: Facts) -> str:
    tick = facts.tick
    if tick.interval is None:
        return "tick: no wake configured"
    cadence = _duration(tick.interval)
    if tick.last_run is None:
        return f"tick: no turn recorded, cadence {cadence}"
    since = _duration(facts.collected_at - tick.last_run)
    return f"tick: last completed turn {since} ago, cadence {cadence}"


def _credential_line(facts: Facts) -> str:
    credential = facts.credential
    if credential.provider is None:
        return "model: no model configured"
    if credential.unreadable is not None:
        return f"model: {credential.provider}, auth store unreadable"
    if credential.absent is not None:
        return f"model: no credential ({credential.absent})"
    if credential.expires is None:
        return f"model: {credential.provider}, expiry unknown"
    remaining = credential.expires - facts.collected_at
    if remaining < 0:
        return f"model: {credential.provider}, renewal due {_duration(-remaining)} ago"
    return f"model: {credential.provider}, renews in {_duration(remaining)}"


def _espn_line(facts: Facts) -> str:
    espn = facts.espn
    if espn.bound_at is None:
        return f"espn: not configured ({espn.unbound})"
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
    except (OSError, ValueError, http.client.HTTPException) as bad:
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
    parser.add_argument(
        "--unit",
        action="append",
        default=[],
        help="a systemd unit that must be running; may be repeated",
    )
    parser.add_argument(
        "--config",
        type=Path,
        help="the agent's configuration, which the wake's cadence is read from",
    )
    parser.add_argument(
        "--gateway-unit",
        help="the unit whose start the wake is given an interval from",
    )
    parser.add_argument(
        "--no-ping", action="store_true", help="print the status and push nothing"
    )
    args = parser.parse_args(argv)

    facts = collect(
        state_dir=args.state_dir,
        units=args.unit,
        config=args.config,
        gateway_unit=args.gateway_unit,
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
