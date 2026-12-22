"""Development HTTP server for this checkout's dashboard."""

import json
import os
import sqlite3
from contextlib import closing
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

from fantasy_state import STATE_DIR_VARIABLE, history_path, open_history

from .snapshot import snapshot

ASSETS = Path(__file__).parent
ROUTES = {
    "/": ("index.html", "text/html"),
    "/matchup": ("index.html", "text/html"),
    "/season": ("index.html", "text/html"),
    "/sources": ("index.html", "text/html"),
    "/dashboard.css": ("dashboard.css", "text/css"),
    "/dashboard.js": ("dashboard.js", "text/javascript"),
}


def sources() -> bytes:
    if not history_path().is_file():
        return b"[]"
    with closing(open_history(readonly=True)) as history:
        return json.dumps(
            [
                {"source": item.source, "last_read": item.last_read}
                for item in history.sources()
            ]
        ).encode()


class Preview(BaseHTTPRequestHandler):
    server: ThreadingHTTPServer

    def do_GET(self) -> None:
        # A page on a different origin must not be able to rebind its hostname
        # to this unauthenticated loopback listener.
        if self.headers.get("Host") != f"127.0.0.1:{self.server.server_port}":
            self.send_error(403)
            return
        path = urlsplit(self.path).path
        if path == "/api/snapshot":
            content = json.dumps(snapshot(), allow_nan=False).encode()
            kind = "application/json"
        elif path == "/api/sources":
            try:
                content = sources()
            except sqlite3.Error:
                self.send_error(503)
                return
            kind = "application/json"
        elif path in ROUTES:
            filename, kind = ROUTES[path]
            content = (ASSETS / filename).read_bytes()
        else:
            self.send_error(404)
            return
        self.send_response(200)
        self.send_header("Content-Type", f"{kind}; charset=utf-8")
        self.send_header("Content-Length", str(len(content)))
        self.send_header("Cache-Control", "no-store")
        self.send_header(
            "Content-Security-Policy", "default-src 'self'; frame-ancestors 'none'"
        )
        self.end_headers()
        self.wfile.write(content)

    def log_request(self, code: int | str = "-", size: int | str = "-") -> None:
        # A page refresh should stay out of the agent's terminal.
        pass


def main() -> None:
    # The caller clears the environment because per-file overrides take
    # precedence over the checkout's state directory.
    os.environ[STATE_DIR_VARIABLE] = str(Path(".run/state").resolve())
    with ThreadingHTTPServer(("127.0.0.1", 0), Preview) as server:
        print(f"Dashboard: http://127.0.0.1:{server.server_port}/", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
