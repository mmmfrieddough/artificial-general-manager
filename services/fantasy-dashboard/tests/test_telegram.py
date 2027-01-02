import asyncio
import json
import subprocess
import sys
import threading
import time
from base64 import urlsafe_b64encode
from collections.abc import AsyncIterator, Iterator
from contextlib import aclosing, closing
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import urlencode

import httpx
import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from fantasy_dashboard import server, stream, telegram
from fantasy_dashboard.stream import STREAM, Matchups
from fantasy_state import (
    LEAGUE,
    STATE_DIR_VARIABLE,
    Installation,
    install_profile,
    open_history,
)

_NOW = 1_800_000_000
_READER = Path(sys.executable).with_name("fantasy-dashboard-reader")


@pytest.fixture
def signer(monkeypatch: pytest.MonkeyPatch) -> Ed25519PrivateKey:
    key = Ed25519PrivateKey.generate()
    monkeypatch.setattr(telegram, "_TELEGRAM", key.public_key())
    monkeypatch.setattr(telegram, "time", lambda: _NOW)
    return key


def launch(
    signer: Ed25519PrivateKey, *, bot: int = 123, user: int = 456, at: int = _NOW
) -> str:
    profile = json.dumps({"id": user, "first_name": "Lee + Zoë"})
    message = f"{bot}:WebAppData\nauth_date={at}\nquery_id=ab+/=\nuser={profile}"
    signature = urlsafe_b64encode(signer.sign(message.encode())).decode().rstrip("=")
    return "tma " + urlencode(
        {
            "user": profile,
            "auth_date": at,
            "hash": "unused",
            "signature": signature,
            "query_id": "ab+/=",
        }
    )


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.fixture
async def client() -> AsyncIterator[httpx.AsyncClient]:
    app = server.dashboard(
        owner=telegram.TelegramOwner(bot_id=123, user_id=456), port=8000
    )
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://127.0.0.1:8000"
    ) as connection:
        yield connection


@pytest.fixture
def reader(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> Iterator[subprocess.Popen[bytes]]:
    # Unix socket names have a short limit, which a full pytest path can exceed.
    with TemporaryDirectory(dir="/tmp") as runtime:
        path = Path(runtime) / "data.sock"
        monkeypatch.setattr(server, "_SOCKET", str(path))
        env = {STATE_DIR_VARIABLE: str(tmp_path), "RUNTIME_DIRECTORY": runtime}
        with subprocess.Popen([_READER], env=env) as process:
            try:
                for _ in range(100):
                    if path.exists() or process.poll() is not None:
                        break
                    time.sleep(0.05)
                assert path.exists()
                yield process
            finally:
                process.terminate()
                assert process.wait(timeout=5) == 0


@pytest.mark.anyio
async def test_launch_and_expiry(
    reader: subprocess.Popen[bytes],
    signer: Ed25519PrivateKey,
    client: httpx.AsyncClient,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    monkeypatch.setenv(STATE_DIR_VARIABLE, str(tmp_path))
    install_profile(Installation(season=2026, league_id=12, team_id=2))
    with closing(open_history()) as history:
        history.record_attempt(
            source=LEAGUE, started_at=1, finished_at=2, outcome="read"
        )

    token = launch(signer)
    headers = {"Authorization": token}
    for path in ("/", "/season", "/matchup", "/sources"):
        assert (await client.get(path)).status_code == 200
    assert (await client.get("/matchup?week=16&team=2")).status_code == 200
    recorded = "/api/matchup/history?week=16"
    assert (await client.get(recorded)).status_code == 401
    assert (await client.get(recorded, headers=headers)).status_code == 404
    sources = await client.get("/api/sources", headers=headers)
    assert sources.json() == [{"source": LEAGUE, "last_read": 2}]
    season = await client.get("/api/season?league_id=13&team_id=1", headers=headers)
    assert season.json()["season"] == 2026
    assert (await client.get("/api/season", headers=headers)).json() == season.json()
    assert (await client.get("/leagues/13/season", headers=headers)).status_code == 404
    for response in (sources, season):
        assert response.headers["cache-control"] == "no-store"
        assert token[4:] not in response.text
        assert token[4:] not in str(response.headers)

    monkeypatch.setattr(telegram, "time", lambda: _NOW + 24 * 3600 - 1)
    assert (await client.get("/api/matchup", headers=headers)).status_code == 200
    monkeypatch.setattr(telegram, "time", lambda: _NOW + 24 * 3600)
    assert (await client.get("/api/season", headers=headers)).status_code == 401
    assert (await client.get("/api/sources", headers=headers)).status_code == 401
    assert (await client.get(recorded, headers=headers)).status_code == 401
    assert token[4:] not in caplog.text


@pytest.mark.anyio
async def test_rejected_before_reading_data(
    signer: Ed25519PrivateKey,
    client: httpx.AsyncClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def unexpected_read(path: str) -> None:
        pytest.fail("An unauthorized request reached a data reader")

    monkeypatch.setattr(server, "_recorded", unexpected_read)
    valid = launch(signer)
    for path in ("/api/matchup", "/api/season", "/api/sources", STREAM):
        assert (await client.get(path)).status_code == 401
        for token in (
            launch(signer, user=457),
            launch(signer, bot=124),
            launch(signer, at=_NOW - 24 * 3600 - 1),
            launch(signer, at=_NOW + 60),
            valid.replace("456", "457", 1),
            valid.replace("ab%2B", "cd%2B"),
            valid + "&auth_date=1",
            valid.replace("signature=", "signature=!"),
            "tma auth_date=0",
            "Bearer " + valid[4:],
        ):
            rejected = await client.get(path, headers={"Authorization": token})
            assert rejected.status_code == 401
            assert not rejected.content


def test_no_deployed_fallback_to_preview(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("AGM_TELEGRAM_BOT_ID", raising=False)
    monkeypatch.setenv("AGM_OWNER_TELEGRAM_ID", "456")
    with pytest.raises(SystemExit):
        server.main()


@pytest.mark.anyio
async def test_no_fallback_when_reader_is_down(
    signer: Ed25519PrivateKey,
    client: httpx.AsyncClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    with TemporaryDirectory(dir="/tmp") as runtime:
        monkeypatch.setattr(server, "_SOCKET", runtime + "/missing")
        headers = {"Authorization": launch(signer)}
        for path in ("/api/matchup", "/api/season", "/api/sources"):
            assert (await client.get(path, headers=headers)).status_code == 503


@pytest.mark.anyio
async def test_open_stream_expires_even_while_quiet(
    reader: subprocess.Popen[bytes],
    signer: Ed25519PrivateKey,
    client: httpx.AsyncClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(telegram, "time", lambda: _NOW + 24 * 3600 - 2)
    headers = {"Authorization": launch(signer)}
    response = await asyncio.wait_for(client.get(STREAM, headers=headers), 4)
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/event-stream")
    assert response.headers["x-accel-buffering"] == "no"
    assert response.text.replace(": alive\n\n", "") == "data: {}\n\n"
    monkeypatch.setattr(telegram, "time", lambda: _NOW + 24 * 3600)
    assert (await client.get(STREAM, headers=headers)).status_code == 401


@pytest.mark.anyio
async def test_slow_page_skips_to_latest_and_last_disconnect_stops_reads() -> None:
    updates: asyncio.Queue[str] = asyncio.Queue()
    stopped = asyncio.Event()
    starts = 0

    async def read() -> AsyncIterator[str]:
        nonlocal starts
        starts += 1
        try:
            while True:
                yield await updates.get()
        finally:
            stopped.set()

    feed = Matchups(read)
    async with asyncio.timeout(2), aclosing(feed.events(None)) as fast:
        updates.put_nowait("1\n")
        assert await anext(fast) == "data: 1\n\n"
        async with aclosing(feed.events(None)) as slow:
            assert await anext(slow) == "data: 1\n\n"
            assert starts == 1
            updates.put_nowait("1\n")
            assert (await anext(fast)).startswith(":")
            for number in ("2", "3"):
                updates.put_nowait(number + "\n")
                assert await anext(fast) == "data: " + number + "\n\n"
            assert await anext(slow) == "data: 3\n\n"
        assert not stopped.is_set()
    await asyncio.wait_for(stopped.wait(), 1)


@pytest.mark.anyio
async def test_view_stays_on_one_line_even_with_unicode_breaks(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    view = {"league": "Lee\u2028Zoë\u0085and\u2029Co."}
    monkeypatch.setattr(stream, "matchup", lambda: view)
    with TemporaryDirectory(dir="/tmp") as directory:
        async with aclosing(stream.snapshots(Path(directory) / "week.sock")) as lines:
            response = httpx.Response(200, content=await anext(lines))
            assert [json.loads(line) async for line in response.aiter_lines()] == [view]


def test_reader_stops_cleanly_with_an_open_stream(
    reader: subprocess.Popen[bytes],
) -> None:
    transport = httpx.HTTPTransport(uds=server._SOCKET, verify=False)
    with (
        httpx.Client(transport=transport) as client,
        client.stream("GET", "http://localhost" + STREAM) as response,
    ):
        lines = response.iter_lines()
        assert json.loads(next(lines)) == {}
        reader.terminate()
        reader.wait(timeout=5)
        # A forced cancellation would truncate the chunked response.
        for line in lines:
            assert json.loads(line) == {}


def test_reader_startup_failure_is_unsuccessful(tmp_path: Path) -> None:
    result = subprocess.run(
        [_READER],
        check=False,
        env={"RUNTIME_DIRECTORY": str(tmp_path / "missing")},
        timeout=5,
    )
    assert result.returncode > 0


@pytest.mark.anyio
async def test_stop_during_a_read_skips_the_next_wait(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    stopping = threading.Event()

    def read() -> dict[str, object]:
        stopping.set()
        return {}

    monkeypatch.setattr(stream, "matchup", read)
    with TemporaryDirectory(dir="/tmp") as directory:
        lines = stream.snapshots(
            Path(directory) / "week.sock", stopping=stopping.is_set
        )
        async with aclosing(lines):
            assert json.loads(await anext(lines)) == {}
            async with asyncio.timeout(0.5):
                assert await anext(lines, None) is None
