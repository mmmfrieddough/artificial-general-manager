import json
import subprocess
import sys
from collections.abc import Iterator
from contextlib import closing, contextmanager
from http.client import HTTPConnection
from pathlib import Path
from urllib.parse import urlsplit

import pytest
from fantasy_state import LEAGUE, open_history_store


@contextmanager
def preview(checkout: Path) -> Iterator[int]:
    checkout.mkdir()
    executable = Path(sys.executable).with_name("fantasy-dashboard-preview")
    with subprocess.Popen(
        [executable], cwd=checkout, env={}, stdout=subprocess.PIPE, text=True
    ) as process:
        try:
            assert process.stdout is not None
            address = urlsplit(process.stdout.readline().split()[-1])
            assert address.hostname == "127.0.0.1"
            assert address.port is not None
            yield address.port
        finally:
            process.terminate()
            process.wait(timeout=5)


def request(
    port: int, path: str, *, method: str = "GET", host: str | None = None
) -> tuple[int, bytes]:
    with closing(HTTPConnection("127.0.0.1", port, timeout=5)) as connection:
        connection.request(method, path, headers={"Host": host} if host else {})
        response = connection.getresponse()
        return response.status, response.read()


def test_previews_follow_only_their_own_checkout(tmp_path: Path) -> None:
    first = tmp_path / "one"
    with preview(first) as one, preview(tmp_path / "two") as two:
        assert one != two
        for route in ("/", "/sources", "/dashboard.js", "/dashboard.css"):
            assert request(one, route)[0] == 200
        assert request(one, "/api/sources") == (200, b"[]")
        assert not (first / ".run").exists()

        path = first / ".run/state/history.sqlite3"
        with closing(open_history_store(path)) as history:
            history.record_attempt(
                source=LEAGUE, started_at=1, finished_at=2, outcome="read"
            )
            status, body = request(one, "/api/sources")
            assert status == 200
            assert json.loads(body) == [{"source": LEAGUE, "last_read": 2}]
            assert request(two, "/api/sources") == (200, b"[]")

    with pytest.raises(ConnectionRefusedError):
        request(one, "/")


def test_preview_exposes_only_its_routes(tmp_path: Path) -> None:
    checkout = tmp_path / "checkout"
    with preview(checkout) as port:
        assert request(port, "/api/sources", host="outside.example")[0] == 403
        assert request(port, "/api/sources", method="POST")[0] == 501
        assert request(port, "/../preview.py")[0] == 404
        state = checkout / ".run/state"
        state.mkdir(parents=True)
        history = state / "history.sqlite3"
        history.write_bytes(b"invalid database")
        assert request(port, "/.run/state/history.sqlite3")[0] == 404
        assert request(port, "/api/sources")[0] == 503
        assert history.read_bytes() == b"invalid database"
