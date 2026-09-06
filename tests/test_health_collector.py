"""A degraded deployment that pings success is indistinguishable from a healthy
one, and a credential in a ping body has already reached a third party. Both
leave no other trace.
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


def _bound_state(agm_state: Path, *, read_at: float | None) -> None:
    """A bound installation with a credential pair, whose last real read was
    at `read_at`, or that has never read at all."""
    agm_state.mkdir(parents=True)
    (agm_state / "espn-profile.json").write_text(
        json.dumps({"season": 2026, "league_id": LEAGUE_ID, "team_id": 4}),
        encoding="utf-8",
    )
    (agm_state / "espn-credentials.json").write_text(
        json.dumps({"swid": SWID, "espn_s2": ESPN_S2}), encoding="utf-8"
    )
    # The profile's own time is the floor staleness is measured from.
    bound_at = NOW - 3 * 3600
    os.utime(agm_state / "espn-profile.json", (bound_at, bound_at))
    if read_at is None:
        return
    cache = open_read_cache(agm_state / "state.sqlite3", source="espn-fantasy")
    cache._now = lambda: read_at
    for dataset in ("league", "teams", "transactions"):
        cache.store(
            CacheKey(dataset=dataset, request=f"https://example.invalid/{dataset}"),
            document="{}",
            etag=None,
        )
    cache.close()


def _facts(collect: ModuleType, agm_state: Path, **overrides: Any) -> Any:
    facts = {
        "collected_at": NOW,
        "uptime": 86400.0,
        "disk": collect.Disk(used=10, available=90),
        "files": collect.read_file_sizes(agm_state),
        "units": (
            collect.Unit("openclaw-gateway.service", "loaded", "active", "running", 0),
        ),
        "espn": collect.read_espn(agm_state),
        "last_turn": NOW - 600,
    }
    facts.update(overrides)
    return collect.Facts(**facts)


def test_every_alarm_fires_and_a_healthy_deployment_raises_none(
    collect: ModuleType, tmp_path: Path
) -> None:
    _bound_state(tmp_path / "agm", read_at=NOW - 2 * 3600)
    facts = _facts(
        collect,
        tmp_path / "agm",
        disk=collect.Disk(used=95, available=5),
        units=(
            collect.Unit("openclaw-gateway.service", "loaded", "failed", "failed", 3),
            collect.Unit(
                "fantasy-events.service", "loaded", "activating", "auto-restart", 1
            ),
        ),
    )

    reasons = collect.failures(facts)

    assert len(reasons) == 3, reasons
    assert reasons[0].startswith("openclaw-gateway.service is failed (failed)")
    assert "journalctl -u openclaw-gateway.service" in reasons[0]
    assert reasons[1].startswith("disk is 95% used, past 90%")
    assert reasons[2].startswith("no ESPN read has succeeded in 2h 0m")
    assert "owner_setup" in reasons[2]

    _bound_state(tmp_path / "fresh", read_at=NOW - 120)
    assert collect.failures(_facts(collect, tmp_path / "fresh")) == []


def test_an_unbound_installation_is_quiet_rather_than_stale(
    collect: ModuleType, tmp_path: Path
) -> None:
    agm_state = tmp_path / "agm"
    agm_state.mkdir()

    facts = _facts(collect, agm_state)

    assert collect.failures(facts) == []
    assert "espn: not configured (no league bound)" in collect.render(facts, [])


def test_a_bound_installation_that_never_read_goes_stale_from_when_it_was_bound(
    collect: ModuleType, tmp_path: Path
) -> None:
    _bound_state(tmp_path / "agm", read_at=None)

    reasons = collect.failures(_facts(collect, tmp_path / "agm"))

    assert len(reasons) == 1
    assert reasons[0].startswith("no ESPN read has succeeded in 3h 0m")


def test_the_body_carries_no_secret_and_nothing_that_names_the_league(
    collect: ModuleType, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv(collect.PING_URL_VARIABLE, PING_URL)
    _bound_state(tmp_path / "agm", read_at=NOW - 60)
    facts = _facts(collect, tmp_path / "agm")

    body = collect.render(facts, collect.failures(facts))

    for value in (SWID, ESPN_S2, str(LEAGUE_ID), PING_URL, PING_URL.rsplit("/", 1)[1]):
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


def test_a_refused_push_reports_the_status_and_not_the_url(
    collect: ModuleType, check: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(collect, "PING_ATTEMPTS", 1)

    with pytest.raises(collect.PingFailed) as refused:
        collect.push(check + "/no-such-route/deeper", ok=True, body="status: ok\n")

    assert "00000000" not in str(refused.value)
