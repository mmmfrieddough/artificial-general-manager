"""The dashboard's loopback backend and local development preview."""

import gzip
import logging
import os
import signal
import socket
import sqlite3
from collections.abc import Callable
from contextlib import closing
from pathlib import Path
from time import monotonic
from types import FrameType

import httpx
import uvicorn
from fantasy_state import STATE_DIR_VARIABLE, history_path, open_history, runner
from starlette.requests import Request
from starlette.responses import JSONResponse, Response, StreamingResponse
from starlette.routing import Route

from .archive import recorded_week
from .snapshot import matchup, season, week
from .stream import STREAM, Matchups, recorded, snapshots
from .telegram import TelegramOwner

_SOCKET = "/run/agm-dashboard/data.sock"
_ASSETS = Path(__file__).parent
_logger = logging.getLogger(__name__)
_PAGES = {
    "/": "matchup.html",
    "/matchup": "matchup.html",
    "/season": "index.html",
    "/sources": "index.html",
}
_FILES = {
    "/connection.js": "text/javascript",
    "/dashboard.css": "text/css",
    "/dashboard.js": "text/javascript",
    "/graph.js": "text/javascript",
    "/matchup.css": "text/css",
    "/matchup.js": "text/javascript",
    "/needle.js": "text/javascript",
    "/navigation.css": "text/css",
    "/navigation.js": "text/javascript",
    "/routes.mjs": "text/javascript",
    "/theme.js": "text/javascript",
}


def sources() -> list[dict[str, object]]:
    if not history_path().is_file():
        return []
    with closing(open_history(readonly=True)) as history:
        return [
            {"source": item.source, "last_read": item.last_read}
            for item in history.sources()
        ]


_VIEWS: dict[str, Callable[..., object]] = {
    "/api/matchup": matchup,
    "/api/matchup/history": recorded_week,
    "/api/matchup/week": week,
    "/api/season": season,
    "/api/sources": sources,
}


def _data(path: str, query: dict[str, int]) -> Response:
    view = _VIEWS.get(path)
    if view is None:
        return Response(status_code=404)
    try:
        data = view(**query)
        return JSONResponse(data, status_code=404 if query and not data else 200)
    except sqlite3.Error:
        _logger.exception("%s could not be read", path)
        return Response(status_code=503)


class _ReaderServer(uvicorn.Server):
    def handle_exit(self, sig: int, frame: FrameType | None) -> None:
        # Uvicorn normally sends the signal to itself again after shutdown.
        # AppArmor allows the reader to receive systemd's stop but not to send it.
        if sig == signal.SIGTERM:
            self.should_exit = True
        else:
            super().handle_exit(sig, frame)


def _view(request: Request, *, local: bool) -> Response:
    path = request.scope["path"]
    query = {}
    if path in ("/api/matchup/history", "/api/season"):
        for key, value in request.query_params.multi_items():
            if path == "/api/season" and key != "team":
                continue
            if (
                (path == "/api/matchup/history" and key not in ("week", "matchup"))
                or key in query
                or not value.isascii()
                or not value.isdecimal()
                or len(value) > 10
                or int(value) < 1
            ):
                return Response(status_code=400)
            query[key] = int(value)
        if path == "/api/matchup/history" and query and "week" not in query:
            return Response(status_code=400)
    return _data(path, query) if local else _recorded(path, query)


def reader() -> None:
    """Serve recorded views. Socket directory permissions control access."""

    runtime = Path(os.environ["RUNTIME_DIRECTORY"])

    def get(request: Request) -> Response:
        if request.method == "GET" and request.scope["path"] == STREAM:
            return StreamingResponse(
                snapshots(runtime / "week.sock", stopping=lambda: server.should_exit)
            )
        return _view(request, local=True)

    config = uvicorn.Config(
        Route("/{path:path}", get),
        uds=str(runtime / "data.sock"),
        access_log=False,
        proxy_headers=False,
        ws="none",
        lifespan="off",
        # A read already in progress can wait five seconds for SQLite.
        timeout_graceful_shutdown=6,
        log_level="warning",
    )
    server = _ReaderServer(config)
    server.run()


def _recorded(path: str, query: dict[str, int]) -> Response:
    if path not in _VIEWS:
        return Response(status_code=404)
    try:
        # The socket carries plain HTTP, so loading certificates would be waste.
        transport = httpx.HTTPTransport(uds=_SOCKET, verify=False)
        with httpx.Client(transport=transport) as client:
            result = client.get("http://localhost" + path, params=query)
    except httpx.HTTPError:
        return Response(status_code=503)
    return Response(
        result.content, status_code=result.status_code, media_type="application/json"
    )


def dashboard(*, owner: TelegramOwner | None, port: int) -> Route:
    feed = Matchups(
        lambda: snapshots(runner.week_socket()) if owner is None else recorded(_SOCKET)
    )

    def get(request: Request) -> Response:
        # This blocks DNS rebinding against the unauthenticated preview.
        # An HTTPS proxy must send the loopback host and port upstream.
        if request.headers.get("host") != f"127.0.0.1:{port}":
            return Response(status_code=403)
        path = request.scope["path"]
        if path in _PAGES:
            html = (_ASSETS / _PAGES[path]).read_text()
            if owner is None:
                html = html.replace("<html ", "<html data-preview ")
            response = Response(html, media_type="text/html")
        elif path in _FILES:
            response = Response(
                (_ASSETS / path[1:]).read_bytes(), media_type=_FILES[path]
            )
        else:
            now = monotonic()
            remaining = (
                owner.remaining(request.headers.get("authorization", ""))
                if owner
                else None
            )
            if remaining == 0:
                response = Response(status_code=401)
            elif path == STREAM and request.method == "GET":
                expires = None if remaining is None else now + remaining
                response = StreamingResponse(
                    feed.events(expires),
                    media_type="text/event-stream",
                    headers={"X-Accel-Buffering": "no"},
                )
            else:
                response = _view(request, local=owner is None)
                if "gzip" in request.headers.get("accept-encoding", ""):
                    # A week of plays is most of a megabyte.
                    response.body = gzip.compress(response.body, compresslevel=5)
                    response.headers["Content-Encoding"] = "gzip"
                    response.headers["Content-Length"] = str(len(response.body))
        ancestors = "'none'" if owner is None else "https://web.telegram.org"
        response.headers["Content-Security-Policy"] = (
            f"default-src 'self'; frame-ancestors {ancestors}"
        )
        response.headers["Cache-Control"] = "no-store"
        response.headers["Referrer-Policy"] = "no-referrer"
        return response

    return Route("/{path:path}", get)


def _serve(port: int, owner: TelegramOwner | None) -> None:
    with socket.create_server(("127.0.0.1", port)) as listener:
        port = listener.getsockname()[1]
        app = dashboard(owner=owner, port=port)
        config = uvicorn.Config(
            app,
            access_log=False,
            proxy_headers=False,
            ws="none",
            lifespan="off",
            timeout_graceful_shutdown=2,
            log_level="warning",
        )
        if owner is None:
            print(f"Dashboard: http://127.0.0.1:{port}/", flush=True)
        uvicorn.Server(config).run(sockets=[listener])


def main() -> None:
    try:
        owner = TelegramOwner(
            bot_id=int(os.environ["AGM_TELEGRAM_BOT_ID"]),
            user_id=int(os.environ["AGM_OWNER_TELEGRAM_ID"]),
        )
    except (KeyError, ValueError):
        raise SystemExit(
            "Set AGM_TELEGRAM_BOT_ID and AGM_OWNER_TELEGRAM_ID to positive integers"
        ) from None
    _serve(8000, owner)


def preview() -> None:
    # The caller clears the environment because per-file overrides take
    # precedence over the checkout's state directory.
    os.environ[STATE_DIR_VARIABLE] = str(Path(".run/state").resolve())
    _serve(0, None)
