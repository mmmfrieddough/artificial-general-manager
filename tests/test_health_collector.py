"""A degraded deployment that pings success is indistinguishable from a healthy
one, and a credential in a ping body or a bearer token in the journal has
already reached where it must not. None of these leaves another trace.
"""

import importlib.util
import json
import os
import sqlite3
import threading
from datetime import UTC, datetime
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from types import ModuleType
from typing import Any, ClassVar

import pytest
from espn_fantasy import EspnCredentials
from espn_fantasy.transport import CacheKey
from fantasy_recorder import SOURCES
from fantasy_state import (
    SIMULATION,
    TEMPLATE,
    Installation,
    history_path,
    install_credentials,
    install_profile,
    open_history,
    open_read_cache,
    profile_path,
    state_path,
)
from fantasy_state.history import Outcome
from fantasy_telemetry import log_file

REPOSITORY = Path(__file__).resolve().parent.parent
COLLECT = REPOSITORY / "infra" / "health" / "collect.py"
SHIPPED_CONFIG = REPOSITORY / "openclaw" / "config" / "openclaw.json"

SWID = "{AAAABBBB-CCCC-DDDD-EEEE-FFFFFFFFFFFF}"
ESPN_S2 = "SECRETESPNS2VALUESECRETESPNS2VALUE"
LEAGUE_ID = 9998887
CHECK_PATH = "/00000000-0000-4000-8000-000000000000"
PING_URL = f"https://hc-ping.com{CHECK_PATH}"

NOW = 1_800_000_000.0


@pytest.fixture(scope="module")
def collect() -> ModuleType:
    spec = importlib.util.spec_from_file_location("collect", COLLECT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """The state files resolve under the collector's own home, as they do for
    every process on the host."""
    monkeypatch.setenv("HOME", str(tmp_path))


def _bind(*, read_at: float | None) -> None:
    """A bound installation with a credential pair, whose last real read was
    at `read_at`, or that has never read at all."""
    install_profile(Installation(season=2026, league_id=LEAGUE_ID, team_id=4))
    install_credentials(EspnCredentials(swid=SWID, espn_s2=ESPN_S2))
    # The profile's own time is the floor staleness is measured from.
    bound_at = NOW - 3 * 3600
    os.utime(profile_path(), (bound_at, bound_at))
    if read_at is None:
        return
    cache = open_read_cache(state_path(), source="espn-fantasy")
    cache._now = lambda: read_at
    for dataset in ("league", "teams", "transactions"):
        cache.store(
            CacheKey(dataset=dataset, request=f"https://example.invalid/{dataset}"),
            document="{}",
            etag=None,
        )
    cache.close()


GATEWAY = "openclaw-gateway.service"
SIX_HOURS = 6 * 3600.0


def _facts(collect: ModuleType, **overrides: Any) -> Any:
    facts = {
        "collected_at": NOW,
        "uptime": 86400.0,
        "disk": collect.Disk(used=10, available=90),
        "files": collect.read_file_sizes(),
        "units": (collect.Unit(GATEWAY, "active", "running", 0, 86000.0),),
        "espn": collect.read_espn(),
        "recorder": collect.read_recorder(),
        "credential": collect.Credential(provider="openai", expires=NOW + 9 * 86400),
        "last_activity": NOW - 600,
        "tick": collect.Tick(interval=SIX_HOURS, last_run=NOW - 600, status="ok"),
        "gateway_unit": GATEWAY,
    }
    facts.update(overrides)
    return collect.Facts(**facts)


def test_every_alarm_fires_and_a_healthy_deployment_raises_none(
    collect: ModuleType, home: None
) -> None:
    _bind(read_at=NOW - 2 * 3600)
    facts = _facts(
        collect,
        disk=collect.Disk(used=95, available=5),
        units=(
            collect.Unit(GATEWAY, "failed", "failed", 3, None),
            collect.Unit(
                "fantasy-events.service", "activating", "auto-restart", 412, 3.0
            ),
        ),
    )

    reasons = collect.failures(facts)

    assert len(reasons) == 4, reasons
    assert reasons[0].startswith(f"{GATEWAY} is failed (failed)")
    assert f"journalctl -u {GATEWAY}" in reasons[0]
    assert reasons[1].startswith(
        "fantasy-events.service has restarted 412 times, the last 3s ago"
    )
    assert reasons[2].startswith("disk is 95% used, past 90%")
    assert reasons[3].startswith("no ESPN read has succeeded in 2h 0m")
    assert "owner_setup" in reasons[3]

    _bind(read_at=NOW - 120)
    assert collect.failures(_facts(collect)) == []


def test_a_wake_that_stopped_running_is_alarmed_on(
    collect: ModuleType, home: None
) -> None:
    """A scheduler that has dropped the wake, or a gateway that no longer
    accepts it, shows nothing else, because its unit stays active."""
    overdue = _facts(
        collect,
        tick=collect.Tick(interval=SIX_HOURS, last_run=NOW - 8 * 3600, status="ok"),
    )

    reasons = collect.failures(overdue)

    assert len(reasons) == 1
    assert reasons[0].startswith("no reconciliation wake has run in 8h 0m")
    assert f"journalctl -u {GATEWAY}" in reasons[0]
    assert "tick: last run 8h 0m ago, ok, cadence 6h 0m" in collect.render(
        overdue, reasons
    )

    late = _facts(
        collect,
        tick=collect.Tick(interval=SIX_HOURS, last_run=NOW - 6.5 * 3600, status="ok"),
    )
    assert collect.failures(late) == [], "an hour of grace absorbs a slow wake"


def test_a_wake_whose_last_run_failed_has_not_run(
    collect: ModuleType, home: None
) -> None:
    """The scheduler records a run that could not hand the wake over as
    readily as one that did, so counting it would keep this alarm quiet for as
    long as every wake is failing."""
    failed = _facts(
        collect,
        tick=collect.Tick(interval=SIX_HOURS, last_run=NOW - 600, status="error"),
    )

    reasons = collect.failures(failed)

    assert len(reasons) == 1
    assert reasons[0].startswith(
        "the reconciliation wake's last run, 10m ago, was recorded as error"
    )
    assert f"journalctl -u {GATEWAY}" in reasons[0]

    # The restart the remedy names clears it until the next wake is owed.
    restarted = _facts(
        collect,
        units=(collect.Unit(GATEWAY, "active", "running", 0, 120.0),),
        tick=collect.Tick(interval=SIX_HOURS, last_run=NOW - 600, status="error"),
    )
    assert collect.failures(restarted) == []


def test_a_gateway_that_just_started_owes_no_wake_yet(
    collect: ModuleType, home: None
) -> None:
    """Otherwise every deploy and every reboot pages the owner."""
    restarted = _facts(
        collect,
        units=(collect.Unit(GATEWAY, "active", "running", 0, 120.0),),
        tick=collect.Tick(interval=SIX_HOURS, last_run=NOW - 3 * 86400, status="ok"),
    )

    assert collect.failures(restarted) == []


def test_no_configured_wake_is_never_overdue(collect: ModuleType, home: None) -> None:
    unconfigured = _facts(collect, tick=collect.Tick(interval=None, last_run=None))

    assert collect.failures(unconfigured) == []
    assert "tick: no wake configured" in collect.render(unconfigured, [])


def test_the_cadence_is_read_from_the_configuration_that_sets_it(
    collect: ModuleType, tmp_path: Path
) -> None:
    """A second copy of the interval would be measured against a value nothing
    keeps in step with the wake it describes. Read from the shipped file, since
    losing it there also silences both credential alarms, which wait on it."""
    assert collect.read_tick_interval(SHIPPED_CONFIG) == SIX_HOURS
    assert collect.read_tick_interval(tmp_path / "absent.json") is None


def _sessions(tmp_path: Path, index: dict[str, Any]) -> Path:
    """The runtime's session rows as it lays them out, keyed as it keys them."""
    state_dir = tmp_path / "state"
    agent = state_dir / "agents" / "main" / "agent"
    agent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(agent / "openclaw-agent.sqlite")
    connection.execute(
        "create table session_nodes (session_key text primary key,"
        " current_session_id text not null, entry_json text not null)"
    )
    connection.executemany(
        "insert into session_nodes values (?, ?, ?)",
        [(key, key, json.dumps(entry)) for key, entry in index.items()],
    )
    connection.commit()
    connection.close()
    return state_dir


def _scheduler(tmp_path: Path, jobs: dict[str, Any]) -> Path:
    """The runtime's scheduler table as it lays it out."""
    state_dir = tmp_path / "state"
    shared = state_dir / "state"
    shared.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(shared / "openclaw.sqlite")
    connection.execute(
        "create table cron_jobs (job_id text primary key, declaration_key text,"
        " state_json text not null default '{}', updated_at integer not null)"
    )
    connection.executemany(
        "insert into cron_jobs values (?, ?, ?, 0)",
        [(key, key, json.dumps(state)) for key, state in jobs.items()],
    )
    connection.commit()
    connection.close()
    return state_dir


def test_the_wake_is_read_from_the_schedulers_own_record_of_it(
    collect: ModuleType, tmp_path: Path
) -> None:
    """Another job's run would stand in for a wake the scheduler has dropped,
    which is the failure this exists to see."""
    config = _config(tmp_path)
    state_dir = _scheduler(
        tmp_path,
        {
            "agm.wake": {
                "nextRunAtMs": (NOW + 3600) * 1000,
                "lastRunAtMs": (NOW - 5 * 3600) * 1000,
                "lastRunStatus": "ok",
                "lastDurationMs": 430,
                "consecutiveErrors": 0,
            },
            "agm.job:waivers": {
                "lastRunAtMs": (NOW - 60) * 1000,
                "lastRunStatus": "ok",
            },
        },
    )

    assert collect.read_tick(state_dir, config) == collect.Tick(
        SIX_HOURS, NOW - 5 * 3600, "ok"
    )

    # Declared but missing reads as never run, so the gateway's start is what
    # the deadline runs from.
    missing = _scheduler(tmp_path / "other", {"agm.job:waivers": {}})
    assert collect.read_tick(missing, config) == collect.Tick(SIX_HOURS, None)


def test_the_collectors_own_failure_to_read_the_wake_is_not_an_overdue_wake(
    collect: ModuleType, tmp_path: Path, home: None
) -> None:
    """A restart cannot repair the collector's read, so the overdue remedy
    would clear the alarm for one cadence and then bring it straight back."""
    state_dir = _auth_store(tmp_path, {})

    unreadable = collect.read_tick(state_dir, _config(tmp_path))
    assert unreadable.unreadable is not None
    facts = _facts(collect, tick=unreadable)
    reasons = collect.failures(facts)
    assert len(reasons) == 1
    assert reasons[0].startswith(
        "the collector could not read the scheduler's record of the"
        " reconciliation wake (no such table: cron_jobs)"
    )
    assert "journalctl -u agm-health.service" in reasons[0]
    assert "tick: run record unreadable, cadence 6h 0m" in collect.render(
        facts, reasons
    )


def test_the_owner_turn_line_counts_channel_sessions_and_nothing_else(
    collect: ModuleType, tmp_path: Path
) -> None:
    """Counting the sessions the deployment writes to itself leaves this line
    unable to read older than one wake cadence, however long the owner has gone
    unanswered."""
    state_dir = _sessions(
        tmp_path,
        {
            "agent:main:deploy-20260909-235951": {
                "lastInteractionAt": (NOW - 80) * 1000
            },
            "agent:main:telegram:1": {"lastInteractionAt": (NOW - 900) * 1000},
        },
    )

    assert collect.read_last_activity(state_dir, _config(tmp_path)) == NOW - 900
    # The channels come from the configuration rather than a list kept here, so
    # without one there is no way to tell a channel session from an internal.
    assert collect.read_last_activity(state_dir, None) is None


def _auth_store(
    tmp_path: Path, profiles: dict[str, Any], *, stored: Any = None
) -> Path:
    """The runtime's auth store as it lays it out. `stored` replaces the whole
    row, for the shapes the runtime would not write but the collector still has
    to survive."""
    state_dir = tmp_path / "state"
    shared = state_dir / "state"
    shared.mkdir(parents=True)
    connection = sqlite3.connect(shared / "openclaw.sqlite")
    connection.execute(
        "create table config_machine_state (state_key text primary key,"
        " value_json text not null, updated_at_ms integer not null)"
    )
    connection.execute(
        "insert into config_machine_state values ('authProfiles.store', ?, 0)",
        (
            json.dumps(
                {"version": 1, "profiles": profiles} if stored is None else stored
            ),
        ),
    )
    connection.commit()
    connection.close()
    return state_dir


def _config(tmp_path: Path) -> Path:
    config = tmp_path / "openclaw.json"
    config.write_text(
        json.dumps(
            {
                "agents": {
                    "defaults": {
                        "model": "openai/gpt-5.6-sol",
                    }
                },
                "plugins": {
                    "entries": {"agm-context": {"config": {"wakeEveryHours": 6}}}
                },
                "channels": {
                    "telegram": {"enabled": True},
                    "slack": {"enabled": False},
                },
            }
        ),
        encoding="utf-8",
    )
    return config


def test_the_stored_model_credential_is_read_and_its_absence_is_alarmed_on(
    collect: ModuleType, tmp_path: Path, home: None
) -> None:
    """No profile is the state the runtime reaches when it has nothing to
    authenticate with, and every turn from that point fails while the units
    stay up and the disk stays empty."""
    config = _config(tmp_path)
    expires = NOW + 9 * 86400
    held = _auth_store(
        tmp_path,
        {
            "openai:default": {
                "type": "oauth",
                "provider": "openai",
                "expires": expires * 1000,
            }
        },
    )

    assert collect.read_credential(held, config) == collect.Credential(
        provider="openai", expires=expires
    )
    assert (
        collect.failures(
            _facts(collect, credential=collect.Credential("openai", expires))
        )
        == []
    )

    empty = collect.read_credential(_auth_store(tmp_path / "other", {}), config)
    assert empty.absent == "no openai profile"
    reasons = collect.failures(_facts(collect, credential=empty))
    assert reasons == [
        (
            "the agent holds no model credential (no openai profile): the deploy"
            " seeds one, so redeploy, and if that leaves it absent replace"
            " CODEX_AUTH_JSON and deploy again"
        )
    ]

    # The deploy's probe turn reports a store it failed to seed, so a gateway
    # that has not owed a wake yet is left to that report.
    starting = _facts(
        collect,
        credential=empty,
        units=(collect.Unit(GATEWAY, "active", "running", 0, 120.0),),
    )
    assert collect.failures(starting) == []


def test_the_collectors_own_failure_to_read_the_store_is_not_a_missing_credential(
    collect: ModuleType, tmp_path: Path, home: None
) -> None:
    """The remedy for a stale credential removes the stored profile. Printing
    it for a store the collector merely could not open tells the owner to
    destroy a credential that was working."""
    config = _config(tmp_path)
    store = _auth_store(tmp_path, {})
    database = store / "state" / "openclaw.sqlite"
    database.write_text("not a database at all", encoding="utf-8")

    unreadable = collect.read_credential(store, config)
    assert unreadable.absent is None
    assert unreadable.unreadable is not None
    reasons = collect.failures(_facts(collect, credential=unreadable))
    assert len(reasons) == 1
    assert reasons[0].startswith("the collector could not read the auth store")
    assert "journalctl -u agm-health.service" in reasons[0]
    assert "logout" not in reasons[0]


def test_a_store_holding_something_other_than_an_object_does_not_kill_the_push(
    collect: ModuleType, tmp_path: Path, home: None
) -> None:
    """An uncaught error here pushes nothing at all, so the deployment goes
    dark until the check's grace lapses and pages with no body to read."""
    store = _auth_store(tmp_path, {}, stored=[])

    assert collect.read_credential(store, _config(tmp_path)).absent == (
        "no openai profile"
    )


def test_no_configured_model_is_neither_reported_nor_alarmed(
    collect: ModuleType, tmp_path: Path, home: None
) -> None:
    """Reading the status by hand is documented to work without `--config`, and
    a run that prints a destructive remedy for an omitted flag is worse than
    one that says nothing."""
    unconfigured = collect.read_credential(tmp_path, None)

    assert unconfigured == collect.Credential(None, None)
    facts = _facts(collect, credential=unconfigured)
    assert collect.failures(facts) == []
    assert "model: no model configured" in collect.render(facts, [])


def test_a_credential_renewed_on_the_next_turn_is_not_a_failure_between_wakes(
    collect: ModuleType, tmp_path: Path, home: None
) -> None:
    """Renewal happens on a turn rather than on a clock, so a quiet host
    legitimately carries an expiry that has just passed. Alarming there would
    fire on every wake interval and teach the owner to dismiss it."""
    quiet = _facts(
        collect, credential=collect.Credential("openai", NOW - SIX_HOURS + 60)
    )
    assert collect.failures(quiet) == []
    assert "renewal due" in collect.render(quiet, [])

    stuck = _facts(
        collect, credential=collect.Credential("openai", NOW - 2 * SIX_HOURS)
    )
    assert collect.failures(stuck) == [
        (
            "the model credential expired 12h 0m ago and has not been renewed:"
            " read the gateway's journal on the host with journalctl -u"
            f" {GATEWAY} for the refresh failure, then replace CODEX_AUTH_JSON,"
            " remove the stored profile with openclaw models auth --agent main"
            " logout <id> --yes, and deploy again"
        )
    ]

    # A rebooted gateway has not yet run the wake that renews it, so without
    # this floor every restart after an outage pages the owner at once.
    rebooted = _facts(
        collect,
        credential=collect.Credential("openai", NOW - 2 * SIX_HOURS),
        units=(collect.Unit(GATEWAY, "active", "running", 0, 3600.0),),
    )
    assert collect.failures(rebooted) == []


def test_a_restart_that_is_old_or_alone_is_not_a_loop(
    collect: ModuleType, home: None
) -> None:
    """A deploy restarts the gateway, and one crash a week ago is not a loop;
    both would otherwise page on every push for the rest of the deployment."""
    facts = _facts(
        collect,
        units=(
            collect.Unit(
                "openclaw-gateway.service", "deactivating", "stop-sigterm", 0, 90.0
            ),
            collect.Unit("fantasy-events.service", "active", "running", 1, 4.0),
            collect.Unit("agm-workspace.service", "active", "exited", 5, 7 * 86400.0),
        ),
    )

    assert collect.failures(facts) == []


def test_an_unbound_installation_is_quiet_rather_than_stale(
    collect: ModuleType, home: None
) -> None:
    facts = _facts(collect)

    assert collect.failures(facts) == []
    assert "espn: not configured (no league bound)" in collect.render(facts, [])


def test_a_bound_installation_that_never_read_goes_stale_from_when_it_was_bound(
    collect: ModuleType, home: None
) -> None:
    _bind(read_at=None)

    reasons = collect.failures(_facts(collect))

    assert len(reasons) == 1
    assert reasons[0].startswith("no ESPN read has succeeded in 3h 0m")


def test_a_state_file_the_collector_cannot_read_is_its_own_failure(
    collect: ModuleType, home: None
) -> None:
    """Otherwise it reads as stale ESPN reads, and the owner is sent to rotate
    cookies the events service is using successfully."""
    _bind(read_at=NOW - 60)
    state_path().write_bytes(b"not a database")

    facts = _facts(collect)
    reasons = collect.failures(facts)

    assert len(reasons) == 1
    assert reasons[0].startswith("the collector could not read state.sqlite3 (")
    assert "journalctl -u agm-health.service" in reasons[0]
    assert "espn: bound, reads unreadable" in collect.render(facts, reasons)


def _history(*attempts: tuple[str, Outcome, float], written_at: float) -> None:
    """The history as the recorder keeps it, with each attempt a source, its
    outcome and when, and the file itself last written at `written_at`."""
    history = open_history()
    for source, outcome, at in attempts:
        history.record_attempt(
            source=source,
            started_at=at,
            finished_at=at,
            outcome=outcome,
            season=2026,
        )
    history.close()
    os.utime(history_path(), (written_at, written_at))


def test_a_recorder_that_stopped_is_alarmed_on_once(
    collect: ModuleType, home: None
) -> None:
    """Its unit stays active while it keeps no attempt, so nothing else shows
    it, and each change ESPN makes meanwhile is misdated by as long as it lasts."""
    _history((TEMPLATE, "read", NOW - 2 * 3600), written_at=NOW - 86400)
    facts = _facts(collect)

    reasons = collect.failures(facts)

    assert reasons == [
        (
            "no attempt has been recorded in 2h 0m: read"
            " fantasy-recorder's log on the host at"
            f" {log_file('fantasy-recorder')} for why, then restart it or"
            " redeploy"
        )
    ]
    assert "recorder: template read 2h 0m ago" in collect.render(facts, reasons)
    assert facts.files["history.sqlite3"] == history_path().stat().st_size

    _history((TEMPLATE, "read", NOW - 120), written_at=0)
    assert collect.failures(_facts(collect)) == []


def test_a_source_whose_reads_keep_failing_is_alarmed_on_alone(
    collect: ModuleType, home: None
) -> None:
    """Its failed attempts are still recorded, so the recorder looks alive, and
    another source reading meanwhile covers nothing for it."""
    _history(
        (TEMPLATE, "read", NOW - 3 * 3600),
        (TEMPLATE, "failed", NOW - 2 * 3600),
        (SIMULATION, "read", NOW - 60),
        (TEMPLATE, "failed", NOW - 60),
        written_at=NOW - 60,
    )
    facts = _facts(collect)

    reasons = collect.failures(facts)

    assert reasons == [
        (
            "no template read has succeeded in 3h 0m: read fantasy-recorder's log"
            f" on the host at {log_file('fantasy-recorder')} for why, then restart"
            " it or redeploy"
        )
    ]
    assert "recorder: simulation read 1m ago, template read 3h 0m ago" in (
        collect.render(facts, reasons)
    )


def test_a_source_read_every_few_hours_is_alarmed_on_after_six_of_its_own_reads(
    collect: ModuleType, home: None
) -> None:
    """Six of the template's polls would alarm on every stretch between two of
    its reads."""
    every = SOURCES[SIMULATION].every
    _history(
        (SIMULATION, "read", NOW - 5 * every),
        (TEMPLATE, "read", NOW - 60),
        written_at=NOW - 60,
    )
    assert collect.failures(_facts(collect)) == []

    _history((TEMPLATE, "read", NOW + every), written_at=NOW + every)
    later = _facts(collect, collected_at=NOW + every + 60)
    assert collect.failures(later) == [
        (
            "no simulation read has succeeded in 18h 1m: read fantasy-recorder's"
            f" log on the host at {log_file('fantasy-recorder')} for why, then"
            " restart it or redeploy"
        )
    ]


def test_a_source_never_read_goes_stale_from_its_first_attempt(
    collect: ModuleType, home: None
) -> None:
    _history(
        (TEMPLATE, "failed", NOW),
        (TEMPLATE, "failed", NOW + 600),
        written_at=NOW + 600,
    )
    soon = _facts(collect, collected_at=NOW + 660)
    assert collect.failures(soon) == []
    assert "recorder: template never read" in collect.render(soon, [])

    _history((TEMPLATE, "failed", NOW + 3 * 3600), written_at=NOW + 3 * 3600)
    later = _facts(collect, collected_at=NOW + 3 * 3600 + 60)
    assert collect.failures(later) == [
        (
            "no template read has succeeded in 3h 1m: read fantasy-recorder's log"
            f" on the host at {log_file('fantasy-recorder')} for why, then restart"
            " it or redeploy"
        )
    ]


def test_a_source_the_recorder_does_not_read_is_left_out(
    collect: ModuleType, home: None
) -> None:
    _history(
        ("retired", "read", NOW - 60 * 86400),
        (TEMPLATE, "read", NOW - 60),
        written_at=NOW - 60,
    )
    facts = _facts(collect)

    reasons = collect.failures(facts)

    assert reasons == []
    assert "recorder: template read 1m ago" in collect.render(facts, reasons)


def test_a_history_never_attempted_goes_stale_from_when_it_was_written(
    collect: ModuleType, home: None
) -> None:
    """A recorder that has kept no attempt since it first started has no
    attempt to measure from, and would otherwise never be alarmed on."""
    _history(written_at=NOW - 3 * 3600)
    facts = _facts(collect)

    reasons = collect.failures(facts)

    assert len(reasons) == 1
    assert reasons[0].startswith("no attempt has been recorded in 3h 0m")
    assert "recorder: no attempt recorded yet" in collect.render(facts, reasons)

    _history(written_at=NOW - 600)
    assert collect.failures(_facts(collect)) == []


def test_no_history_yet_is_quiet_rather_than_stale(
    collect: ModuleType, home: None
) -> None:
    facts = _facts(collect)

    assert collect.failures(facts) == []
    body = collect.render(facts, [])
    assert "recorder: no history yet" in body
    assert "history.sqlite3 absent" in body


def test_a_history_the_collector_cannot_read_is_its_own_failure(
    collect: ModuleType, home: None
) -> None:
    """Otherwise it reads as a recorder that stopped, and the owner is sent to
    restart one that is recording."""
    history_path().parent.mkdir(parents=True, exist_ok=True)
    history_path().write_bytes(b"not a database")

    facts = _facts(collect)
    reasons = collect.failures(facts)

    assert len(reasons) == 1
    assert reasons[0].startswith("the collector could not read history.sqlite3 (")
    assert "journalctl -u agm-health.service" in reasons[0]
    assert "recorder: history unreadable" in collect.render(facts, reasons)


def test_the_body_carries_no_secret_and_nothing_that_names_the_league(
    collect: ModuleType, home: None
) -> None:
    _bind(read_at=NOW - 60)
    facts = _facts(collect)

    body = collect.render(facts, collect.failures(facts))

    for value in (SWID, ESPN_S2, str(LEAGUE_ID)):
        assert value not in body
    assert "espn: bound, last read 1m ago; league 1m, teams 1m, transactions 1m" in body


class _Recorder(BaseHTTPRequestHandler):
    received: ClassVar[list[tuple[str, str, str]]] = []

    def do_POST(self) -> None:
        length = int(self.headers.get("Content-Length", "0"))
        body = self.rfile.read(length).decode("utf-8")
        self.received.append((self.command, self.path, body))
        known = self.path in (CHECK_PATH, f"{CHECK_PATH}/fail")
        self.send_response(200 if known else 404)
        self.end_headers()
        self.wfile.write(b"OK" if known else b"not found")

    def log_message(self, format: str, *args: Any) -> None:
        pass


@pytest.fixture
def check() -> Any:
    _Recorder.received = []
    server = HTTPServer(("127.0.0.1", 0), _Recorder)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_port}{CHECK_PATH}"
    finally:
        server.shutdown()


def test_a_failing_status_reaches_the_failure_endpoint_with_its_reason(
    collect: ModuleType, check: str
) -> None:
    body = "status: failing\n- disk is 95% used, past 90%: free space on the host\n"

    collect.push(check, ok=False, body=body)
    collect.push(check, ok=True, body="status: ok\n")

    assert _Recorder.received == [
        ("POST", f"{CHECK_PATH}/fail", body),
        ("POST", CHECK_PATH, "status: ok\n"),
    ]


def test_a_push_that_did_not_arrive_reports_why_and_never_the_url(
    collect: ModuleType, check: str
) -> None:
    """The URL is a bearer token and the collector's errors reach the journal."""
    with pytest.raises(collect.PingFailed) as refused:
        collect.push(check + "/no-such-route", ok=True, body="status: ok\n")
    assert str(refused.value) == "the check answered 404 Not Found"

    with pytest.raises(collect.PingFailed) as malformed:
        collect.push(PING_URL.removeprefix("https://"), ok=True, body="status: ok\n")
    assert CHECK_PATH[1:] not in str(malformed.value)


def _log(tmp_path: Path, *lines: tuple[float, str]) -> Path:
    """Gateway output as the host's unit appends it: each line its own time."""
    path = tmp_path / "gateway.log"
    path.write_text(
        "".join(
            f"{datetime.fromtimestamp(at, UTC).isoformat()} {text}\n"
            for at, text in lines
        ),
        encoding="utf-8",
    )
    return path


def test_plugin_failures_the_gateway_logged_this_hour_are_alarmed_on(
    collect: ModuleType, tmp_path: Path
) -> None:
    dropped = (
        "[plugins] [hooks] before_prompt_build handler from agm-context failed:"
        " EISDIR: illegal operation on a directory, read"
    )
    missing = (
        "[plugins] agm-context: no current fantasy reference this turn, failed:"
        " spawn fantasy-reference ENOENT"
    )
    log = _log(
        tmp_path,
        (NOW - 7200, "[plugins] agm-context: no current fantasy reference this turn"),
        (NOW - 600, dropped),
        (NOW - 300, missing),
        (NOW - 200, "[gateway] ready"),
    )
    facts = _facts(collect, plugin=collect.read_plugin_log(log, NOW))

    reasons = collect.failures(facts)
    body = collect.render(facts, reasons)

    remedy = f"read the gateway's log on the host at {log} for why"
    assert reasons == [
        (
            "a context plugin handler failed 1 time(s) in the last hour, the"
            f" latest 10m ago: {remedy}"
        ),
        (
            "the fantasy reference could not be built for 1 turn(s) in the last"
            f" hour, the latest 5m ago: {remedy}"
        ),
    ]
    assert "plugin: 1 failed handler(s), 1 missing reference(s)" in body
    assert "ENOENT" not in body and "EISDIR" not in body


def test_a_quiet_hour_and_an_unread_log_say_so(
    collect: ModuleType, tmp_path: Path
) -> None:
    quiet = _log(tmp_path, (NOW - 60, "[gateway] ready"))
    facts = _facts(collect, plugin=collect.read_plugin_log(quiet, NOW))
    assert collect.failures(facts) == []
    assert "plugin: no failure in the last hour" in collect.render(facts, [])

    missing = collect.read_plugin_log(tmp_path / "absent.log", NOW)
    reasons = collect.failures(_facts(collect, plugin=missing))
    assert len(reasons) == 1
    assert reasons[0].startswith("the collector could not read the gateway's log")


def test_the_gateway_log_named_on_the_command_line_is_the_one_read(
    collect: ModuleType, home: None, tmp_path: Path
) -> None:
    """Without the log there is no plugin line and no plugin alarm, so an
    argument that stopped reaching the facts would read as a quiet hour."""
    log = _log(tmp_path, (NOW, "[gateway] ready"))

    facts = collect.collect(
        state_dir=tmp_path, units=[], config=None, gateway_unit=None, gateway_log=log
    )

    assert facts.plugin is not None and facts.plugin.path == log
