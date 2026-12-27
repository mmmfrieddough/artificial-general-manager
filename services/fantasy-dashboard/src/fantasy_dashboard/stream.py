"""Live matchup delivery. Only the reader and preview open the state files."""

import asyncio
import json
import socket
import sqlite3
from collections.abc import AsyncGenerator, AsyncIterator, Callable
from contextlib import suppress
from pathlib import Path
from time import monotonic

import httpx

from .snapshot import matchup

STREAM = "/api/matchup/stream"


async def snapshots(
    path: Path, *, stopping: Callable[[], bool] = lambda: False
) -> AsyncGenerator[str]:
    """Send one JSON line per read on the private connection. A quiet second
    also calls for a read: scores and the age of a poll can change on their own."""
    loop = asyncio.get_running_loop()
    with socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as sock:
        sock.setblocking(False)
        while not stopping():
            if not sock.getsockname():
                # The preview can start before its state directory exists.
                # Closing a Unix socket leaves its path behind.
                with suppress(OSError):
                    if path.is_socket():
                        path.unlink()
                    sock.bind(str(path))
            data = await asyncio.to_thread(matchup)
            # Escape Unicode line separators inside names and play descriptions.
            # The private HTTP client treats those as line breaks too.
            line = json.dumps(data, allow_nan=False, separators=(",", ":"))
            yield line + "\n"
            # A blocked read can leave less than one poll interval for shutdown.
            if stopping():
                return
            if sock.getsockname():
                with suppress(TimeoutError):
                    await asyncio.wait_for(loop.sock_recv(sock, 1), timeout=1)
                    # One read covers every commit in a burst.
                    with suppress(BlockingIOError):
                        while sock.recv(1):
                            pass
            else:
                await asyncio.sleep(1)


async def recorded(socket_path: str) -> AsyncIterator[str]:
    transport = httpx.AsyncHTTPTransport(uds=socket_path, verify=False)
    async with (
        httpx.AsyncClient(transport=transport) as client,
        client.stream("GET", "http://localhost" + STREAM) as response,
    ):
        response.raise_for_status()
        async for line in response.aiter_lines():
            yield line + "\n"


class Matchups:
    """Share one reader connection while any page is watching. A slow page
    picks up the latest value whenever it can send again."""

    def __init__(self, read: Callable[[], AsyncIterator[str]]) -> None:
        self.read = read
        self.watchers: set[asyncio.Event] = set()
        self.latest: str | None = None
        self.task: asyncio.Task[None] | None = None

    def publish(self, value: str | None) -> None:
        self.latest = value
        for changed in self.watchers:
            changed.set()

    async def follow(self) -> None:
        try:
            async for line in self.read():
                self.publish(line)
        except (httpx.HTTPError, sqlite3.Error):
            pass
        finally:
            # A new page can start another reader before cancellation finishes.
            if self.task is asyncio.current_task():
                self.publish(None)

    async def events(self, expires: float | None) -> AsyncGenerator[str]:
        """Stream until the monotonic deadline, or indefinitely for a preview."""
        changed = asyncio.Event()
        self.watchers.add(changed)
        if self.task is None or self.task.done():
            self.task = asyncio.create_task(self.follow())
        elif self.latest is not None:
            changed.set()
        previous = None
        try:
            while True:
                remaining = None if expires is None else expires - monotonic()
                await asyncio.wait_for(changed.wait(), remaining)
                changed.clear()
                if self.latest is None or (
                    expires is not None and monotonic() >= expires
                ):
                    return
                event = (
                    ": alive\n\n"
                    if self.latest == previous
                    else "data: " + self.latest + "\n"
                )
                previous = self.latest
                yield event
        except TimeoutError:
            return
        finally:
            self.watchers.remove(changed)
            if not self.watchers:
                self.task.cancel()
                self.task = None
                self.latest = None
