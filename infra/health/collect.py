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
from itertools import takewhile
from pathlib import Path
from typing import Any

from espn_fantasy.transport import CACHE_SOURCE
from fantasy_events import POLL_INTERVAL
from fantasy_recorder import SERVICE as RECORDER
from fantasy_recorder import SOURCES as RECORDER_SOURCES
from fantasy_state import POLL_INTERVAL as RECORDER_POLL_INTERVAL
from fantasy_state import (
    SourceState,
    bound_league,
    credentials_path,
    history_path,
    observations_path,
    open_history,
    open_read_cache,
    profile_path,
    state_path,
)
from fantasy_state.store import open_database
from fantasy_telemetry import log_file

AGENT = "main"

WAKE_JOB = "agm.wake"
"""The declaration key the agent's plugin keeps the reconciliation wake under
in the runtime's scheduler."""

DISK_ALARM = 0.90
"""Fraction of the filesystem in use past which the owner is paged."""

STALE_AFTER = 6 * POLL_INTERVAL
"""Seconds without a successful ESPN read past which a bound installation is
failing to work: six polls lost in a row rather than one slow one."""

UNRECORDED_AFTER = 6 * RECORDER_POLL_INTERVAL
"""Seconds without a recorded attempt past which the recorder has stopped
recording, by the same measure."""

MISSED_READS = 6
"""Reads in a row a recorder source can miss before it is alarmed on, by the same
measure, counted in its own reads since the sources read at different paces."""

TICK_GRACE = 3600.0
"""Seconds past the reconciliation cadence before a wake that should have run
counts as overdue. The floor below already absorbs a gateway restart."""

LOOPING_RESTARTS = 3
RECENT_RESTART = 600.0
"""A unit restarted this many times whose latest start is this recent is
crash-looping. The start limit does not catch one that runs for more than a
moment before dying, and it reads as active or activating on every sample."""

RUNNING = frozenset({"active", "activating", "reloading", "deactivating"})
"""Unit states that are not a failure. The two transitions are what a restart
looks like for a few seconds, and a deploy restarts the gateway."""

PLUGIN_RECORD = Path("agm-context") / "outcomes.json"
"""Where the context plugin records what its handlers did, under the runtime's
state directory. The plugin's `outcomes.mjs` writes the same path."""

BUILT = "built"
"""The outcome the plugin records for a reference that reached its turn. Any
other says why it did not."""

FAILING_RUNS = 3
"""Failures in a row at which one of the context plugin's handlers counts as
broken rather than unlucky. A single failure is a turn without what that
handler adds, which the agent works around; the next success ends the run,
however long it takes to come."""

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
class Recorder:
    """`written_at` is the history file's own modification time, the floor a
    history with no attempt in it goes stale from, and `None` where there is no
    history yet. `sources` are the recorder's own: a history can also hold
    others that nothing will add to, such as a retired source's. `unreadable` is
    the collector's own failure to read the history."""

    written_at: float | None
    sources: tuple[SourceState, ...] = ()
    unreadable: str | None = None


@dataclass(frozen=True)
class Credential:
    """The model credential in the runtime's own auth store.

    `absent` says there is none, and `unreadable` is the collector's own
    failure to look, which carries a different owner action because the
    credential may be perfectly good. A `provider` of `None` is a
    configuration naming no model, which is neither reported nor alarmed.
    """

    provider: str | None
    expires: float | None
    absent: str | None = None
    unreadable: str | None = None


@dataclass(frozen=True)
class Tick:
    """The reconciliation wake's cadence, and the scheduler's record of its
    latest run.

    A run is the scheduler handing the wake to the gateway and the gateway
    accepting it. It says nothing about whether the turn that follows finishes.
    `unreadable` is the collector's own failure to read the record.
    """

    interval: float | None
    last_run: float | None
    status: str | None = None
    unreadable: str | None = None


@dataclass(frozen=True)
class Build:
    """One turn's reference: when it ended, how long it took against the stop the
    plugin gave it, and whether it was built."""

    at: float
    seconds: float
    limit: float
    outcome: str


@dataclass(frozen=True)
class Handler:
    """How many runs in a row a handler has failed, and when that last changed."""

    failing: int
    at: float


@dataclass(frozen=True)
class PluginRecord:
    """What the context plugin recorded of its handlers: its latest reference
    builds, oldest first, and every other handler that has failed. Empty where
    the plugin has written nothing yet. `unreadable` is the collector's own
    failure to read the record."""

    builds: tuple[Build, ...] = ()
    handlers: tuple[tuple[str, Handler], ...] = ()
    unreadable: str | None = None


@dataclass(frozen=True)
class Facts:
    collected_at: float
    uptime: float
    disk: Disk
    files: dict[str, int | None]
    units: tuple[Unit, ...]
    espn: Espn
    recorder: Recorder
    credential: Credential
    last_activity: float | None
    tick: Tick
    gateway_unit: str | None
    plugin: PluginRecord = PluginRecord()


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
    for path in (state_path(), observations_path(), history_path()):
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


def read_recorder() -> Recorder:
    history = history_path()
    if not history.is_file():
        return Recorder(None)
    written_at = history.stat().st_mtime
    try:
        store = open_history(readonly=True)
        try:
            return Recorder(
                written_at,
                tuple(s for s in store.sources() if s.source in RECORDER_SOURCES),
            )
        finally:
            store.close()
    except sqlite3.Error as failure:
        return Recorder(written_at, unreadable=str(failure))


def _agent_store(state_dir: Path) -> Path:
    return state_dir / "agents" / AGENT / "agent" / "openclaw-agent.sqlite"


def read_last_activity(state_dir: Path, config: Path | None) -> float | None:
    """When a message last arrived on a channel for this agent to answer.

    From the senders the runtime records against each session, not from a
    session's own last interaction: a channel's messages share their session
    with the wake, jobs and events, which touch that too but are no sender, and
    the deploy's probe speaks as an operator rather than through a channel.
    """
    channels = read_channels(config)
    store = _agent_store(state_dir)
    if not channels or not store.is_file():
        return None
    try:
        connection = open_database(store, (), readonly=True)
        try:
            rows = connection.execute(
                "select identity_namespace, last_prompted_at from session_participants"
            ).fetchall()
        finally:
            connection.close()
    except sqlite3.Error:
        return None
    arrived = []
    for namespace, prompted in rows:
        try:
            sender = json.loads(namespace)
        except ValueError:
            continue
        if (
            isinstance(sender, dict)
            and sender.get("pluginId") in channels
            and isinstance(prompted, int | float)
        ):
            arrived.append(prompted)
    return max(arrived) / 1000.0 if arrived else None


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
    """The channels the configuration enables, rather than a second list of
    channel names kept here."""
    channels = _configured(config).get("channels")
    if not isinstance(channels, dict):
        return ()
    return tuple(
        name
        for name, settings in channels.items()
        if isinstance(settings, dict) and settings.get("enabled")
    )


def _shared_store(state_dir: Path) -> Path:
    return state_dir / "state" / "openclaw.sqlite"


def read_tick(state_dir: Path, config: Path | None) -> Tick:
    interval = read_tick_interval(config)
    store = _shared_store(state_dir)
    if interval is None or not store.is_file():
        return Tick(interval, None)
    try:
        started, status = _last_wake_run(store)
    except (sqlite3.Error, ValueError) as failure:
        return Tick(interval, None, unreadable=str(failure))
    return Tick(interval, started, status)


def _last_wake_run(store: Path) -> tuple[float | None, str | None]:
    """The scheduler keeps each job's latest run in the job's own row. A job
    declared but missing has no row, and reads the same as one that has never
    run."""
    connection = open_database(store, (), readonly=True)
    try:
        row = connection.execute(
            "select state_json from cron_jobs where declaration_key = ?"
            " order by updated_at desc limit 1",
            (WAKE_JOB,),
        ).fetchone()
    finally:
        connection.close()
    state = json.loads(row[0]) if row else None
    if not isinstance(state, dict):
        return None, None
    started = state.get("lastRunAtMs")
    status = state.get("lastRunStatus")
    return (
        started / 1000.0 if isinstance(started, int | float) else None,
        status if isinstance(status, str) else None,
    )


def read_credential(state_dir: Path, config: Path | None) -> Credential:
    provider = read_model_provider(config)
    if provider is None:
        return Credential(None, None)
    store = _shared_store(state_dir)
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

    The runtime keeps its shared auth profiles as one row of its shared state.
    Read-only, because the gateway owns this file and writes to it whenever it
    renews. Through the project's own opener, which waits on a writer holding
    the file rather than reporting it busy; the runtime owns this schema, so
    there are no migrations of ours to hand it.
    """
    connection = open_database(store, (), readonly=True)
    try:
        rows = connection.execute(
            "select value_json from config_machine_state"
            " where state_key = 'authProfiles.store'"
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
    plugins = _configured(config).get("plugins", {})
    entries = plugins.get("entries") if isinstance(plugins, dict) else None
    plugin = entries.get("agm-context") if isinstance(entries, dict) else None
    settings = plugin.get("config") if isinstance(plugin, dict) else None
    hours = settings.get("wakeEveryHours") if isinstance(settings, dict) else None
    return float(hours) * 3600 if isinstance(hours, int | float) else None


def read_plugin_record(state_dir: Path) -> PluginRecord:
    """What the context plugin recorded of its handlers. A record in a shape
    this collector does not know reads as unreadable rather than as fewer
    failures, since a dropped entry could hide a run of them."""
    try:
        payload = json.loads((state_dir / PLUGIN_RECORD).read_text(encoding="utf-8"))
        return PluginRecord(
            builds=tuple(
                Build(
                    float(build["at"]),
                    float(build["seconds"]),
                    float(build["limit"]),
                    str(build["outcome"]),
                )
                for build in payload.get("builds", [])
            ),
            handlers=tuple(
                (name, Handler(int(handler["failing"]), float(handler["at"])))
                for name, handler in sorted(payload.get("handlers", {}).items())
            ),
        )
    except FileNotFoundError:
        return PluginRecord()
    except OSError as error:
        return PluginRecord(unreadable=error.strerror or type(error).__name__)
    except (ValueError, LookupError, TypeError, AttributeError) as error:
        return PluginRecord(unreadable=str(error) or type(error).__name__)


def _agent_default(config: Path | None, key: str) -> Any:
    defaults = _configured(config).get("agents", {})
    defaults = defaults.get("defaults") if isinstance(defaults, dict) else None
    return defaults.get(key) if isinstance(defaults, dict) else None


def collect(
    *,
    state_dir: Path,
    units: Sequence[str],
    config: Path | None,
    gateway_unit: str | None,
) -> Facts:
    now = time.time()
    return Facts(
        collected_at=now,
        uptime=time.clock_gettime(
            getattr(time, "CLOCK_BOOTTIME", time.CLOCK_MONOTONIC)
        ),
        disk=read_disk(Path("/")),
        files=read_file_sizes(),
        units=read_units(units),
        espn=read_espn(),
        recorder=read_recorder(),
        credential=read_credential(state_dir, config),
        last_activity=read_last_activity(state_dir, config),
        tick=read_tick(state_dir, config),
        gateway_unit=gateway_unit,
        plugin=read_plugin_record(state_dir),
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
    reasons.extend(tick_failures(facts))
    reasons.extend(credential_failures(facts))
    reasons.extend(plugin_failures(facts))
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
    reasons.extend(recorder_failures(facts))
    return reasons


def recorder_failures(facts: Facts) -> list[str]:
    """Whether the recorder is still recording, and each of its sources being
    read while it is due."""
    recorder = facts.recorder
    if recorder.unreadable is not None:
        return [
            (
                f"the collector could not read {history_path().name}"
                f" ({recorder.unreadable}): read its journal on the host with"
                " journalctl -u agm-health.service, then redeploy"
            )
        ]
    if recorder.written_at is None:
        return []
    remedy = (
        f"read {RECORDER}'s log on the host at {log_file(RECORDER)} for why, then"
        " restart it or redeploy"
    )
    latest = max([recorder.written_at, *(source.latest for source in recorder.sources)])
    age = facts.collected_at - latest
    if age > UNRECORDED_AFTER:
        return [f"no attempt has been recorded in {_duration(age)}: {remedy}"]
    reasons = []
    for source in recorder.sources:
        if source.due_since is None:
            continue
        age = facts.collected_at - max(source.due_since, source.last_read or 0.0)
        if age <= MISSED_READS * RECORDER_SOURCES[source.source].every:
            continue
        since = (
            f"since it fell due {_duration(age)} ago"
            if source.last_read is not None and source.due_since > source.last_read
            else f"in {_duration(age)}"
        )
        reasons.append(f"no {source.source} read has succeeded {since}: {remedy}")
    return reasons


def tick_failures(facts: Facts) -> list[str]:
    """Whether the scheduler is still running the wake and the gateway still
    accepting it. Only a run the scheduler recorded as ok counts, so a wake whose
    latest run failed is overdue from the gateway's start alone."""
    tick = facts.tick
    if tick.unreadable is not None:
        return [
            (
                "the collector could not read the scheduler's record of the"
                f" reconciliation wake ({tick.unreadable}): read its journal on"
                " the host with journalctl -u agm-health.service, then redeploy"
            )
        ]
    succeeded = tick.last_run if tick.status == "ok" else None
    overdue = _overdue_since(facts, succeeded)
    if overdue is None:
        return []
    remedy = (
        "read the gateway's journal on the host with journalctl -u"
        f" {facts.gateway_unit}, then restart it or redeploy"
    )
    if tick.last_run is not None and succeeded is None:
        since = _duration(facts.collected_at - tick.last_run)
        return [
            (
                f"the reconciliation wake's last run, {since} ago, was recorded"
                f" as {tick.status or 'unknown'}: {remedy}"
            )
        ]
    return [f"no reconciliation wake has run in {_duration(overdue)}: {remedy}"]


def plugin_failures(facts: Facts) -> list[str]:
    """The context plugin's handlers that keep failing. The error itself stays
    in the gateway's log: it can carry what the body must not."""
    plugin = facts.plugin
    if plugin.unreadable is not None:
        return [
            (
                f"the collector could not read the context plugin's record"
                f" ({plugin.unreadable}): read its journal on the host with"
                " journalctl -u agm-health.service, then redeploy"
            )
        ]
    remedy = "read the gateway's log on the host for why"
    reasons = []
    unbuilt = list(
        takewhile(lambda build: build.outcome != BUILT, reversed(plugin.builds))
    )
    if len(unbuilt) >= FAILING_RUNS:
        latest = unbuilt[0]
        since = _duration(facts.collected_at - latest.at)
        reasons.append(
            f"the fantasy reference was not built on the last {len(unbuilt)} turns,"
            f" the latest {since} ago ({latest.outcome}): {remedy}"
        )
    for name, handler in plugin.handlers:
        if handler.failing >= FAILING_RUNS:
            since = _duration(facts.collected_at - handler.at)
            reasons.append(
                f"the context plugin's {name} handler failed its last"
                f" {handler.failing} runs, the latest {since} ago: {remedy}"
            )
    return reasons


def _overdue_since(facts: Facts, *stamps: float | None) -> float | None:
    """How far past the wake deadline the latest of these stamps is.

    The deadline is one cadence and its grace, measured from the later of the
    stamps and the gateway's own start, because a gateway that has only just
    started has not yet run the wake it owes. Given no stamp at all this answers
    how long a wake has been owed since the gateway came up, which is what a
    state only a turn writes is waiting on.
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

    Both wait on the deadline the wake does. Renewal is written on a turn
    rather than on a clock; absence waits too, since the deploy's own probe
    turn is what reports a store it failed to seed. Where the gateway's start
    is not known, which is a run given no units, nothing is owed and these
    report without alarming.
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
                " replace CODEX_AUTH_JSON and deploy again"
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
            " replace CODEX_AUTH_JSON, remove the stored profile with"
            " openclaw models auth --agent main logout <id> --yes, and deploy"
            " again"
        )
    ]


def _gateway_started(facts: Facts) -> float | None:
    for unit in facts.units:
        if unit.name == facts.gateway_unit and unit.active_for is not None:
            return facts.collected_at - unit.active_for
    return None


def render(facts: Facts, reasons: Sequence[str]) -> str:
    """The compact status the dashboard shows. Facts only: no credential
    material, no session, and nothing that names the league or the owner."""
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
    lines.append(_recorder_line(facts))
    lines.append(_credential_line(facts))
    lines.append(_tick_line(facts))
    lines.extend(_plugin_lines(facts))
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
    if tick.unreadable is not None:
        return f"tick: run record unreadable, cadence {cadence}"
    if tick.last_run is None:
        return f"tick: no run recorded, cadence {cadence}"
    since = _duration(facts.collected_at - tick.last_run)
    status = tick.status or "unknown"
    return f"tick: last run {since} ago, {status}, cadence {cadence}"


def _plugin_lines(facts: Facts) -> list[str]:
    plugin = facts.plugin
    if plugin.unreadable is not None:
        return ["plugin: record unreadable"]
    failing = [
        f"{name} failed {handler.failing} run(s) in a row"
        for name, handler in plugin.handlers
        if handler.failing
    ]
    return [
        _reference_line(facts),
        f"plugin: {'; '.join(failing) or 'no handler failing'}",
    ]


def _reference_line(facts: Facts) -> str:
    builds = facts.plugin.builds
    if not builds:
        return "reference: no build recorded"
    latest = builds[-1]
    since = _duration(facts.collected_at - latest.at)
    took = f"{latest.seconds:.1f}s of {latest.limit:.0f}s"
    unbuilt = sum(build.outcome != BUILT for build in builds)
    tally = f"{unbuilt} of the last {len(builds)} not built"
    if latest.outcome == BUILT:
        return f"reference: built {since} ago in {took}, {tally}"
    return f"reference: {latest.outcome} {since} ago after {took}, {tally}"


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


def _recorder_line(facts: Facts) -> str:
    recorder = facts.recorder
    if recorder.written_at is None:
        return "recorder: no history yet"
    if recorder.unreadable is not None:
        return "recorder: history unreadable"
    if not recorder.sources:
        return "recorder: no attempt recorded yet"
    return "recorder: " + ", ".join(
        f"{source.source} not due"
        if source.due_since is None
        else f"{source.source} never read"
        if source.last_read is None
        else f"{source.source} read"
        f" {_duration(facts.collected_at - source.last_read)} ago"
        for source in recorder.sources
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
        help="the runtime's state directory, where its session index and the"
        " context plugin's record sit",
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
