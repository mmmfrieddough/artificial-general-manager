"""The ESPN request record reaching a service's structured log.

Its sink is the root logger, which drops an informational record when nothing
configures a handler, and a service recording nothing looks like a quiet week.
"""

import json
import logging
from collections.abc import Iterator
from pathlib import Path

import anyio
import httpx
import pytest
from espn_fantasy import EspnCredentials
from espn_fantasy.transport import EspnHttpClient
from fantasy_telemetry import configure

SWID = "{AAAABBBB-CCCC-DDDD-EEEE-FFFFFFFFFFFF}"
ESPN_S2 = "SECRETESPNS2VALUE"
LEAGUE_URL = (
    "https://lm-api-reads.fantasy.espn.com"
    "/apis/v3/games/ffl/seasons/2026/segments/0/leagues/9998887"
)


@pytest.fixture(autouse=True)
def restore_root_logger() -> Iterator[None]:
    root = logging.getLogger()
    handlers, level = list(root.handlers), root.level
    yield
    for handler in list(root.handlers):
        root.removeHandler(handler)
        if handler not in handlers:
            handler.close()
    for handler in handlers:
        root.addHandler(handler)
    root.setLevel(level)


async def read_league() -> None:
    client = EspnHttpClient(
        credentials=lambda: EspnCredentials(swid=SWID, espn_s2=ESPN_S2),
        transport=httpx.MockTransport(
            lambda request: httpx.Response(200, json={"ok": True})
        ),
    )
    await client.get_json(operation="league_settings", url=LEAGUE_URL)
    await client.aclose()


def test_a_request_attempt_reaches_the_service_log(tmp_path: Path) -> None:
    destination = tmp_path / "espn-fantasy-mcp.jsonl"
    configure(service="espn-fantasy-mcp", destination=destination)

    anyio.run(read_league)

    written = destination.read_text()
    (record,) = [json.loads(line) for line in written.splitlines()]
    assert record["service"] == "espn-fantasy-mcp"
    assert record["espn_transport"] == {
        "operation": "league_settings",
        "method": "GET",
        "attempt": 1,
        "outcome": "ok",
        "status_code": 200,
        "latency_seconds": record["espn_transport"]["latency_seconds"],
        "response_bytes": 11,
        "retry_reason": None,
        "server_directed_delay": None,
        "cooldown_active": False,
        "profile_version": record["espn_transport"]["profile_version"],
    }
    assert ESPN_S2 not in written
    assert SWID not in written
