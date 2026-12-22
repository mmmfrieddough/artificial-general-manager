"""Development HTTP server. Only the checkout's recorder summary is visible."""

import json
import sqlite3
from contextlib import closing
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

from fantasy_state import open_history_store

ASSETS = Path(__file__).parent
ROUTES = {
    "/": ("index.html", "text/html"),
    "/sources": ("index.html", "text/html"),
    "/dashboard.css": ("dashboard.css", "text/css"),
    "/dashboard.js": ("dashboard.js", "text/javascript"),
}


def sources(path: Path) -> bytes:
    if not path.is_file():
        return b"[]"
    with closing(open_history_store(path, readonly=True)) as history:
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
        if path == "/api/sources":
            try:
                content = sources(Path(".run/state/history.sqlite3"))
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
    with ThreadingHTTPServer(("127.0.0.1", 0), Preview) as server:
        print(f"Dashboard: http://127.0.0.1:{server.server_port}/", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
