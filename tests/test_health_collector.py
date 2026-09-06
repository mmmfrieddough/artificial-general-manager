"""A degraded deployment that pings success is indistinguishable from a healthy
one, and a credential in a ping body or a bearer token in the journal has
already reached where it must not. None of these leaves another trace.
"""

import importlib.util
import json
import os
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from types import ModuleType
from typing import Any, ClassVar

import pytest
from espn_fantasy.transport import CacheKey
from fantasy_state import open_read_cache

COLLECT = Path(__file__).resolve().parent.parent / "infra" / "health" / "collect.py"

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
def home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """The state files resolve under the collector's own home, as they do for
    every process on the host."""
    monkeypatch.setenv("HOME", str(tmp_path))
    state = tmp_path / ".local" / "state" / "agm"
    state.mkdir(parents=True)
    return state


def _bind(state: Path, *, read_at: float | None) -> None:
    """A bound installation with a credential pair, whose last real read was
    at `read_at`, or that has never read at all."""
    profile = state / "espn-profile.json"
    profile.write_text(
        json.dumps({"season": 2026, "league_id": LEAGUE_ID, "team_id": 4}),
        encoding="utf-8",
    )
    (state / "espn-credentials.json").write_text(
        json.dumps({"swid": SWID, "espn_s2": ESPN_S2}), encoding="utf-8"
    )
    # The profile's own time is the floor staleness is measured from.
    bound_at = NOW - 3 * 3600
    os.utime(profile, (bound_at, bound_at))
    if read_at is None:
        return
    cache = open_read_cache(state / "state.sqlite3", source="espn-fantasy")
    cache._now = lambda: read_at
    for dataset in ("league", "teams", "transactions"):
        cache.store(
            CacheKey(dataset=dataset, request=f"https://example.invalid/{dataset}"),
            document="{}",
            etag=None,
        )
    cache.close()


def _facts(collect: ModuleType, **overrides: Any) -> Any:
    facts = {
        "collected_at": NOW,
        "uptime": 86400.0,
        "disk": collect.Disk(used=10, available=90),
        "files": collect.read_file_sizes(),
        "units": (
            collect.Unit("openclaw-gateway.service", "active", "running", 0, 86000.0),
        ),
        "espn": collect.read_espn(),
        "last_turn": NOW - 600,
    }
    facts.update(overrides)
    return collect.Facts(**facts)


def test_every_alarm_fires_and_a_healthy_deployment_raises_none(
    collect: ModuleType, home: Path
) -> None:
    _bind(home, read_at=NOW - 2 * 3600)
    facts = _facts(
        collect,
        disk=collect.Disk(used=95, available=5),
        units=(
            collect.Unit("openclaw-gateway.service", "failed", "failed", 3, None),
            collect.Unit(
                "fantasy-events.service", "activating", "auto-restart", 412, 3.0
            ),
        ),
    )

    reasons = collect.failures(facts)

    assert len(reasons) == 4, reasons
    assert reasons[0].startswith("openclaw-gateway.service is failed (failed)")
    assert "journalctl -u openclaw-gateway.service" in reasons[0]
    assert reasons[1].startswith(
        "fantasy-events.service has restarted 412 times, the last 3s ago"
    )
    assert reasons[2].startswith("disk is 95% used, past 90%")
    assert reasons[3].startswith("no ESPN read has succeeded in 2h 0m")
    assert "owner_setup" in reasons[3]

    _bind(home, read_at=NOW - 120)
    assert collect.failures(_facts(collect)) == []


def test_a_restart_that_is_old_or_alone_is_not_a_loop(
    collect: ModuleType, home: Path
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
    collect: ModuleType, home: Path
) -> None:
    facts = _facts(collect)

    assert collect.failures(facts) == []
    assert "espn: not configured (no league bound)" in collect.render(facts, [])


def test_a_bound_installation_that_never_read_goes_stale_from_when_it_was_bound(
    collect: ModuleType, home: Path
) -> None:
    _bind(home, read_at=None)

    reasons = collect.failures(_facts(collect))

    assert len(reasons) == 1
    assert reasons[0].startswith("no ESPN read has succeeded in 3h 0m")


def test_a_state_file_the_collector_cannot_read_is_its_own_failure(
    collect: ModuleType, home: Path
) -> None:
    """Otherwise it reads as stale ESPN reads, and the owner is sent to rotate
    cookies the events service is using successfully."""
    _bind(home, read_at=NOW - 60)
    (home / "state.sqlite3").write_bytes(b"not a database")

    facts = _facts(collect)
    reasons = collect.failures(facts)

    assert len(reasons) == 1
    assert reasons[0].startswith("the collector could not read state.sqlite3 (")
    assert "journalctl -u agm-health.service" in reasons[0]
    assert "espn: bound, reads unreadable" in collect.render(facts, reasons)


def test_the_body_carries_no_secret_and_nothing_that_names_the_league(
    collect: ModuleType, home: Path
) -> None:
    _bind(home, read_at=NOW - 60)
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
